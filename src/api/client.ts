import { Platform } from 'react-native';
import { File, UploadType } from 'expo-file-system';
import { getSettings } from './settings';
import { SHOW_DEV_TOOLS } from '../utils/devTools';

/**
 * 우리 백엔드(FastAPI, backend/) 공통 요청 함수. API 형식은 backend/docs/api_schema.md.
 * 서버 주소는 빌드할 때 들어간 EXPO_PUBLIC_API_BASE_URL 하나 (APK = ngrok 고정 주소, docs/run-and-build.md).
 * - `npm run dev` 는 이 값을 이 PC의 Wi-Fi 주소로 채워 Expo 개발 서버를 띄운다.
 * - 개발 모드(Expo Go)나 개발용 기능을 켠 빌드(EXPO_PUBLIC_SHOW_DEV_TOOLS=1)에서만 설정 → 서버 주소로 바꿀 수 있다.
 */
const ENV_BASE_URL = process.env.EXPO_PUBLIC_API_BASE_URL?.trim() || '';

export function normalizeBaseUrl(url: string) {
  const trimmed = url.trim().replace(/\/+$/, '');
  if (!trimmed) return '';
  return /^https?:\/\//i.test(trimmed) ? trimmed : `http://${trimmed}`;
}

/**
 * 설정에 저장한 서버 주소를 쓰는 경우: 개발 모드(Expo Go — 데모 계정도 여기서만 있음) 또는 개발용 빌드.
 * 릴리스 APK는 __DEV__가 false라 빌드에 들어간 주소만 쓴다. 설정 화면이 주소 칸을 보여주는 조건과 맞출 것
 */
const ALLOW_SERVER_OVERRIDE = __DEV__ || SHOW_DEV_TOOLS;

export function getApiBaseUrl(): string | null {
  const override = ALLOW_SERVER_OVERRIDE ? normalizeBaseUrl(getSettings().serverUrl) : '';
  return override || normalizeBaseUrl(ENV_BASE_URL) || null;
}

/** 빌드할 때 들어간 기본 주소 (설정 화면 안내용) */
export const DEFAULT_API_BASE_URL = normalizeBaseUrl(ENV_BASE_URL) || null;

export function hasBackend() {
  return !!getApiBaseUrl();
}

const DEFAULT_TIMEOUT_MS = 10000;

/** ngrok 무료 주소는 브라우저처럼 보이는 요청에 안내 페이지를 끼워 넣음 → 이 헤더로 건너뜀 (다른 서버에는 영향 없음) */
const BASE_HEADERS = { Accept: 'application/json', 'ngrok-skip-browser-warning': '1' };

const NO_SERVER_MESSAGE = '서버 주소가 없어요. 앱을 다시 설치하거나 관리자에게 알려 주세요.';
const NETWORK_MESSAGE = '서버에 연결할 수 없어요. 인터넷 연결을 확인하고 잠시 후 다시 시도해 주세요.';

/** 로그인 후 auth.ts가 설정. 모든 요청에 Authorization 헤더로 붙음 */
let authToken: string | null = null;
export function setAuthToken(token: string | null) {
  authToken = token;
}
export function getAuthToken() {
  return authToken;
}

/** 토큰이 만료되면(401) 불림 → AuthProvider가 로그인 화면으로 보냄 */
let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorized = handler;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    /** 서버 오류 코드 (backend/docs/api_schema.md 7절, 예: 'service_unavailable'). 연결 실패는 'network' */
    public code: string = 'unknown',
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

/** 서버 오류 코드 → 사용자에게 보여줄 문구 */
function messageFor(status: number, code: string, serverMessage?: string) {
  if (status === 401) return '로그인이 만료됐어요. 다시 로그인해 주세요.';
  if (status === 503) return 'AI 채점 서버가 아직 준비 중이에요. 잠시 후 다시 시도해 주세요.';
  if (status === 429) return '요청이 너무 많아요. 잠시 후 다시 시도해 주세요.';
  if (status === 404) return serverMessage ?? '찾을 수 없어요.';
  if (status >= 500) return '서버에 문제가 생겼어요. 잠시 후 다시 시도해 주세요.';
  return serverMessage ?? `요청을 처리하지 못했어요 (${code}).`;
}

type ApiInit = RequestInit & { timeoutMs?: number };

export async function apiFetch<T>(path: string, init: ApiInit = {}): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiError(0, NO_SERVER_MESSAGE, 'no_server');
  const { timeoutMs = DEFAULT_TIMEOUT_MS, ...rest } = init;
  const isForm = typeof FormData !== 'undefined' && rest.body instanceof FormData;

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let res: Response;
  try {
    res = await fetch(base + path, {
      ...rest,
      headers: {
        ...BASE_HEADERS,
        // FormData는 fetch가 boundary를 붙인 Content-Type을 직접 넣어야 함
        ...(isForm || rest.body == null ? {} : { 'Content-Type': 'application/json' }),
        ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
        ...rest.headers,
      },
      signal: controller.signal,
    });
  } catch (e) {
    console.warn(`[api] 요청 실패 ${path}:`, e instanceof Error ? e.message : e);
    throw new ApiError(0, NETWORK_MESSAGE, 'network');
  } finally {
    clearTimeout(timer);
  }

  if (!res.ok) {
    let body: { code?: string; message?: string } = {};
    try {
      body = await res.json();
    } catch {
      // 본문 없음
    }
    const code = body.code ?? `http_${res.status}`;
    if (res.status === 401 && authToken) onUnauthorized?.();
    if (body.message) console.warn(`[api] ${path} ${res.status} ${code}: ${body.message}`);
    throw new ApiError(res.status, messageFor(res.status, code, undefined), code);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

/**
 * 녹음 파일 업로드 (multipart). /evaluate, /game/speak 공용.
 * - 앱: expo-file-system의 네이티브 업로드(UploadTask). React Native fetch + FormData 파일 업로드가
 *   안드로이드에서 서버에 닿지도 못하고 "Network request failed"로 끝나는 경우가 있어서(2026-11-28 실기기) 이 경로를 쓴다.
 * - 웹: 녹음이 blob 주소라 fetch + FormData.
 */
export async function apiUpload<T>(
  path: string,
  file: { uri: string; fieldName: string; mimeType: string; fileName: string },
  fields: Record<string, string>,
  timeoutMs = 60000,
): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiError(0, NO_SERVER_MESSAGE, 'no_server');
  const headers: Record<string, string> = { ...BASE_HEADERS };
  if (authToken) headers.Authorization = `Bearer ${authToken}`;

  let status: number;
  let text: string;
  try {
    if (Platform.OS === 'web') {
      const blob = await (await fetch(file.uri)).blob();
      const form = new FormData();
      form.append(file.fieldName, blob, file.fileName);
      Object.entries(fields).forEach(([k, v]) => form.append(k, v));
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeoutMs);
      try {
        const res = await fetch(base + path, { method: 'POST', body: form, headers, signal: controller.signal });
        status = res.status;
        text = await res.text();
      } finally {
        clearTimeout(timer);
      }
    } else {
      const task = new File(file.uri).createUploadTask(base + path, {
        httpMethod: 'POST',
        uploadType: UploadType.MULTIPART,
        fieldName: file.fieldName,
        mimeType: file.mimeType,
        parameters: fields,
        headers,
      });
      let timer: ReturnType<typeof setTimeout> | undefined;
      const timeout = new Promise<never>((_, reject) => {
        timer = setTimeout(() => reject(new Error(`timeout ${timeoutMs}ms`)), timeoutMs);
      });
      try {
        const res = await Promise.race([task.uploadAsync(), timeout]);
        status = res.status;
        text = res.body;
      } finally {
        clearTimeout(timer);
      }
    }
  } catch (e) {
    console.warn(`[api] 업로드 실패 ${path}:`, e instanceof Error ? e.message : e);
    throw new ApiError(0, '서버에 녹음을 보내지 못했어요. 인터넷 연결을 확인하고 잠시 후 다시 시도해 주세요.', 'network');
  }

  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    // JSON 아님
  }
  if (status < 200 || status >= 300) {
    const err = (body ?? {}) as { code?: string; message?: string };
    const code = err.code ?? `http_${status}`;
    if (status === 401 && authToken) onUnauthorized?.();
    console.warn(`[api] ${path} ${status} ${code}: ${err.message ?? text.slice(0, 200)}`);
    throw new ApiError(status, messageFor(status, code), code);
  }
  return body as T;
}

/** GET /health — 설정 화면 연결 확인 */
export type Health = {
  status: string;
  version?: string;
  model_backend: string;
  model_status: string;
  warmup_status?: string;
  ready: boolean;
};

export function getHealth() {
  return apiFetch<Health>('/health', { timeoutMs: 5000 });
}
