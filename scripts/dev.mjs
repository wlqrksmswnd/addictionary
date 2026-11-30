#!/usr/bin/env node
/**
 * 명령 하나로 백엔드(Docker) + 앱(Expo)을 띄운다.
 *
 *   npm run dev            백엔드 + 앱 (Expo 개발 서버)
 *   npm run dev -- --mock  모델 파일 없이 mock 모델로
 *   npm run server         백엔드 + 공개 주소(ngrok)만 (APK 시연 때)
 *   npm run dev:stop       백엔드 끄기
 *
 * .env 에 NGROK_AUTHTOKEN·NGROK_DOMAIN 이 있으면 ngrok 컨테이너도 띄워 https://<NGROK_DOMAIN> 으로 공개한다.
 * APK에는 이 주소가 빌드할 때 들어간다(EAS 환경 변수 EXPO_PUBLIC_API_BASE_URL, docs/run-and-build.md).
 *
 * 설정은 저장소 최상위 .env 하나 (형식은 .env.example).
 * 백엔드 비밀값은 Docker 컨테이너로만 가고, 앱에는 EXPO_PUBLIC_* 값만 들어간다.
 */
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, readFileSync, writeFileSync, mkdtempSync } from 'node:fs';
import { networkInterfaces, tmpdir } from 'node:os';
import { join, resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const ENV_PATH = join(ROOT, '.env');
const COMPOSE = join(ROOT, 'backend', 'docker-compose.yml');
const CHECKPOINT_DIR = join(ROOT, 'backend', 'checkpoints');
const MODEL_FILES = ['phoneme_model.pt', 'vocab.json', 'export_info.json'];

const args = new Set(process.argv.slice(2));
const useMock = args.has('--mock');
const serverOnly = args.has('--server');
const stop = args.has('--stop');

/**
 * Docker를 설치하기 전에 켜 둔 터미널·앱은 PATH가 예전 그대로라 `docker`를 못 찾는다.
 * PATH에 없으면 Docker Desktop 기본 설치 위치(전체 사용자 / 이 사용자만)를 직접 찾아 PATH 앞에 붙인다.
 */
function ensureDockerOnPath() {
  if (process.platform !== 'win32') return;
  if (spawnSync('docker', ['--version'], { encoding: 'utf8' }).status === 0) return;
  const candidates = [
    join(process.env.ProgramFiles ?? 'C:\\Program Files', 'Docker', 'Docker', 'resources', 'bin'),
    join(process.env.LOCALAPPDATA ?? '', 'Programs', 'DockerDesktop', 'resources', 'bin'),
  ];
  const found = candidates.find((dir) => existsSync(join(dir, 'docker.exe')));
  if (found) {
    const key = Object.keys(process.env).find((k) => k.toLowerCase() === 'path') ?? 'Path';
    process.env[key] = `${found};${process.env[key] ?? ''}`;
  }
}
ensureDockerOnPath();

const log = (msg) => console.log(`\x1b[35m[addictionary]\x1b[0m ${msg}`);
function fail(msg) {
  console.error(`\x1b[31m[addictionary] ${msg}\x1b[0m`);
  process.exit(1);
}

function parseEnv(text) {
  const out = {};
  for (const line of text.split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$/);
    if (m) out[m[1]] = m[2].replace(/^["']|["']$/g, '');
  }
  return out;
}

// down 은 tunnel 설정과 상관없이 ngrok 까지 끄도록 항상 profile 을 붙인다
function compose(envFile, { tunnel = false } = {}, ...rest) {
  const profile = tunnel ? ['--profile', 'tunnel'] : [];
  return spawnSync('docker', ['compose', '-f', COMPOSE, '--env-file', envFile, ...profile, ...rest], {
    stdio: 'inherit',
    env: { ...process.env, ENV_FILE: envFile },
  });
}

// ── 1. 설정 파일 ──────────────────────────────────────────────
if (!existsSync(ENV_PATH)) {
  fail('.env 가 없어요. .env.example 을 복사해 .env 로 만들고 값을 채워 주세요.');
}
const env = parseEnv(readFileSync(ENV_PATH, 'utf8'));
const ngrokDomain = (env.NGROK_DOMAIN ?? '').trim().replace(/^https?:\/\//, '').replace(/\/+$/, '');
const useTunnel = !!(ngrokDomain && (env.NGROK_AUTHTOKEN ?? '').trim());
const publicUrl = useTunnel ? `https://${ngrokDomain}` : null;

// ── 2. Docker ────────────────────────────────────────────────
const docker = spawnSync('docker', ['info', '--format', '{{.ServerVersion}}'], { encoding: 'utf8' });
if (docker.error) {
  fail('Docker 를 찾을 수 없어요. Docker Desktop 을 설치하고 켠 뒤 다시 실행해 주세요: https://www.docker.com/products/docker-desktop/');
}
if (docker.status !== 0) {
  fail('Docker Desktop 이 꺼져 있어요. Docker Desktop 을 켜고 고래 아이콘이 멈추면 다시 실행해 주세요.');
}

if (stop) {
  compose(ENV_PATH, { tunnel: true }, 'down');
  process.exit(0);
}

// ── 3. 모델 파일 ─────────────────────────────────────────────
let envFile = ENV_PATH;
if (useMock) {
  // MODEL_BACKEND 만 바꾼 임시 사본 (원본 .env 는 그대로)
  const text = readFileSync(ENV_PATH, 'utf8').replace(/^\s*MODEL_BACKEND\s*=.*$/m, '');
  envFile = join(mkdtempSync(join(tmpdir(), 'addictionary-')), '.env');
  writeFileSync(envFile, `${text}\nMODEL_BACKEND=mock\n`);
  log('mock 모델로 띄워요 (점수는 실제 채점이 아니에요).');
} else if ((env.MODEL_BACKEND ?? 'mock') === 'custom') {
  const missing = MODEL_FILES.filter((f) => !existsSync(join(CHECKPOINT_DIR, f)));
  if (missing.length) {
    fail(
      `모델 파일이 없어요: ${missing.join(', ')}\n` +
        `  학습 팀이 내보낸 폴더(export/)의 파일을 backend/checkpoints/ 에 그대로 넣어 주세요.\n` +
        `  모델 없이 화면만 보려면: npm run dev -- --mock`,
    );
  }
}

// ── 4. 백엔드 실행 ────────────────────────────────────────────
log('백엔드를 띄우는 중이에요 (처음에는 이미지 빌드로 몇 분 걸려요)…');
const up = compose(envFile, { tunnel: useTunnel }, 'up', '--build', '-d');
if (up.status !== 0) fail('docker compose up 이 실패했어요. 위 로그를 확인해 주세요.');

const port = env.API_PORT || '8000';
const local = `http://localhost:${port}`;

async function waitReady(timeoutMs) {
  const started = Date.now();
  let last = '';
  while (Date.now() - started < timeoutMs) {
    try {
      const res = await fetch(`${local}/health`);
      if (res.ok) {
        const h = await res.json();
        const line = `model=${h.model_backend} 상태=${h.model_status} warmup=${h.warmup_status}`;
        if (line !== last) log(`서버: ${line}`);
        last = line;
        if (h.model_status === 'error') {
          fail('모델을 불러오지 못했어요. 원인은 서버 로그에 있어요: docker compose -f backend/docker-compose.yml logs api');
        }
        if (h.ready) return h;
      }
    } catch {
      // 아직 뜨는 중
    }
    await new Promise((r) => setTimeout(r, 2000));
  }
  fail(`서버가 ${Math.round(timeoutMs / 1000)}초 안에 준비되지 않았어요. 로그: docker compose -f backend/docker-compose.yml logs api`);
}

await waitReady(5 * 60 * 1000);

// ── 5. 폰에서 접속할 PC 주소 ───────────────────────────────────
function lanAddress() {
  const isPrivate = (ip) => /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(ip);
  const candidates = [];
  for (const [name, addrs] of Object.entries(networkInterfaces())) {
    for (const a of addrs ?? []) {
      if (a.family !== 'IPv4' || a.internal || !isPrivate(a.address)) continue;
      // 가상 어댑터(WSL·Docker·VirtualBox)는 뒤로
      const virtual = /vEthernet|WSL|Docker|VirtualBox|VMware|Hyper-V/i.test(name);
      const wifi = /Wi-?Fi|Wireless|WLAN|en0/i.test(name);
      candidates.push({ ip: a.address, rank: virtual ? 2 : wifi ? 0 : 1 });
    }
  }
  candidates.sort((x, y) => x.rank - y.rank);
  return candidates[0]?.ip ?? 'localhost';
}

const lanIp = lanAddress();
const apiUrl = `http://${lanIp}:${port}`;
log(`서버 준비 완료 → ${apiUrl}  (문서: ${local}/docs)`);
log('폰이 PC와 같은 Wi-Fi 에 있어야 해요. 연결이 안 되면 Windows 방화벽에서 8000번 포트를 허용해 주세요.');

// ── 6. 공개 주소 (ngrok) ──────────────────────────────────────
async function checkPublic(timeoutMs) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    try {
      const res = await fetch(`${publicUrl}/health`, { headers: { 'ngrok-skip-browser-warning': '1' } });
      if (res.ok) return true;
    } catch {
      // 터널이 아직 연결 중
    }
    await new Promise((r) => setTimeout(r, 2000));
  }
  return false;
}

if (useTunnel) {
  if (await checkPublic(60 * 1000)) {
    log(`공개 주소 준비 완료 → ${publicUrl}  (APK는 이 주소로 접속, 이 PC가 켜져 있는 동안만)`);
  } else {
    log(`⚠ 공개 주소(${publicUrl})에 연결되지 않아요. NGROK_AUTHTOKEN·NGROK_DOMAIN 을 확인하고 로그를 보세요: docker compose -f backend/docker-compose.yml logs ngrok`);
  }
} else if (serverOnly) {
  log('공개 주소 없이 띄웠어요 (.env 에 NGROK_AUTHTOKEN·NGROK_DOMAIN 이 없음) → APK는 같은 Wi-Fi 에서도 접속할 수 없어요.');
}

if (serverOnly) {
  log('끌 때: npm run dev:stop');
  process.exit(0);
}

// ── 7. 앱 ────────────────────────────────────────────────────
// VMware·WSL 같은 가상 어댑터가 있으면 Expo가 QR에 엉뚱한 주소(예: 192.168.44.1)를 넣어
// 폰이 무한 로딩되다 끊긴다 → 서버와 같은 Wi-Fi 주소로 고정
log(`Expo 개발 서버를 켜요… (폰 접속 주소: exp://${lanIp}:8081)`);
const expo = spawn('npx', ['expo', 'start', ...process.argv.slice(2).filter((a) => !a.startsWith('--mock'))], {
  cwd: ROOT,
  stdio: 'inherit',
  shell: process.platform === 'win32',
  env: { ...process.env, EXPO_PUBLIC_API_BASE_URL: apiUrl, REACT_NATIVE_PACKAGER_HOSTNAME: lanIp },
});
expo.on('exit', (code) => {
  log('앱 서버를 껐어요. 백엔드는 계속 켜져 있어요 (끌 때: npm run dev:stop).');
  process.exit(code ?? 0);
});
