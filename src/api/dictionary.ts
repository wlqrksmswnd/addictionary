import type { WordLookup } from '../types/api';

/**
 * 단어 발음 조회 = Free Dictionary API(발음기호) + Wikimedia Commons(음성 파일).
 * - 뜻은 쓰지 않는다 (2026-11-22 결정).
 * - Free Dictionary(https://dictionaryapi.dev): 키 없음, 공개 사용량 제한 없음(비공식 서비스).
 * - 주의(2026-11-22 확인): Free Dictionary가 주는 음성 주소(api.dictionaryapi.dev/media/...)는 404/403으로 막혀 있음.
 *   그래서 응답의 sourceUrl(Commons 파일 번호 curid)로 Commons API에서 mp3 변환본 주소를 받아 쓴다.
 * - 데이터 출처: Wiktionary / Wikimedia Commons (CC BY-SA) → 앱에 출처 표시 필요.
 *
 * 서버가 준비되면 백엔드 `GET /dictionary/{word}`로 교체 (서버에서 캐시 + 음성 없을 때 TTS).
 */
const DICT_URL = 'https://api.dictionaryapi.dev/api/v2/entries/en/';
const COMMONS_API = 'https://commons.wikimedia.org/w/api.php';
const TIMEOUT_MS = 8000;

export class WordNotFoundError extends Error {
  constructor(word: string) {
    super(`'${word}'을(를) 사전에서 찾지 못했어요.`);
    this.name = 'WordNotFoundError';
  }
}

type RawPhonetic = { text?: string; audio?: string; sourceUrl?: string };
type RawEntry = { word: string; phonetic?: string; phonetics?: RawPhonetic[] };

const cache = new Map<string, WordLookup>();

/** 영어 단어 한 개인지 (문자, 아포스트로피, 하이픈만) */
export function isSingleEnglishWord(text: string) {
  return /^[A-Za-z]+(?:['-][A-Za-z]+)*$/.test(text.trim());
}

async function fetchWithTimeout(url: string) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    return await fetch(url, { signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

export async function lookupWord(input: string): Promise<WordLookup> {
  const word = input.trim().toLowerCase();
  const cached = cache.get(word);
  if (cached) return cached;

  let res: Response;
  try {
    res = await fetchWithTimeout(DICT_URL + encodeURIComponent(word));
  } catch {
    throw new Error('사전 서버에 연결할 수 없어요. 인터넷 연결을 확인해 주세요.');
  }
  if (res.status === 404) throw new WordNotFoundError(word);
  if (!res.ok) throw new Error(`사전 서버 오류 (${res.status})`);

  const entries = (await res.json()) as RawEntry[];
  const { ipa, audioSource } = pickPronunciation(entries);
  // 음성은 실패해도 발음기호만으로 결과를 돌려준다 (음성 없음 → 나중에 TTS)
  const audioUrl = audioSource ? await resolveCommonsAudio(audioSource).catch(() => undefined) : undefined;

  const result: WordLookup = { word: entries[0]?.word ?? word, ipa, audioUrl };
  cache.set(word, result);
  return result;
}

const isUs = (p: RawPhonetic) => !!p.audio && /-us\.mp3$/i.test(p.audio);
/** /…/ 형태의 일반 발음기호. […] 정밀 표기(예: light → [ɫɐɪ̯ʔ])는 학습자에게 어려워서 뒤로 미룸 */
const isBroad = (p: RawPhonetic) => !!p.text && p.text.startsWith('/');

/**
 * 음성: 미국식(-us) → 아무 음성. (실제 파일은 sourceUrl의 Commons 파일)
 * 발음기호: 미국 음성의 /…/ → 음성 있는 /…/ → 아무 /…/ → 대표 phonetic → 아무 표기.
 */
function pickPronunciation(entries: RawEntry[]) {
  const phonetics = entries.flatMap((e) => e.phonetics ?? []);
  const withAudio = phonetics.filter((p) => p.audio && p.sourceUrl);
  const audio = withAudio.find(isUs) ?? withAudio[0];

  const ipa =
    phonetics.find((p) => isUs(p) && isBroad(p))?.text ??
    withAudio.find(isBroad)?.text ??
    phonetics.find(isBroad)?.text ??
    entries.find((e) => e.phonetic)?.phonetic ??
    phonetics.find((p) => p.text)?.text;

  return { ipa, audioSource: audio?.sourceUrl };
}

type CommonsResponse = {
  query?: {
    pages?: Record<string, { videoinfo?: { url?: string; derivatives?: { type?: string; src: string }[] }[] }>;
  };
};

/**
 * Commons 파일 페이지 주소(…?curid=711339)를 실제 재생 주소로 바꾼다.
 * 원본은 .ogg라 iOS에서 재생이 안 되므로 mp3 변환본을 우선 사용.
 */
async function resolveCommonsAudio(sourceUrl: string): Promise<string | undefined> {
  const curid = sourceUrl.match(/curid=(\d+)/)?.[1];
  if (!curid) return undefined;

  const params = `action=query&pageids=${curid}&prop=videoinfo&viprop=url|derivatives&format=json&origin=*`;
  const res = await fetchWithTimeout(`${COMMONS_API}?${params}`);
  if (!res.ok) return undefined;

  const data = (await res.json()) as CommonsResponse;
  const info = data.query?.pages?.[curid]?.videoinfo?.[0];
  if (!info) return undefined;
  const mp3 = info.derivatives?.find((d) => d.type === 'audio/mpeg')?.src;
  return mp3 ?? info.url?.split('?')[0];
}
