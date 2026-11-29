import AsyncStorage from '@react-native-async-storage/async-storage';
import type { StudyItem, StudyItemType } from '../types/api';
import { apiFetch, getAuthToken, hasBackend } from './client';

/**
 * 내 단어·문장 저장소.
 * - Google 로그인(서버 토큰 있음): 백엔드 `GET/POST/DELETE /me/sentences` (backend/docs/api_schema.md 12절)
 *   서버는 글자만 저장하므로 단어의 발음기호·음성 주소는 기기에 따로 저장(META_KEY)
 * - 게스트·데모: 기기 안(AsyncStorage, 웹은 localStorage)
 */
// v2: 예시 데이터의 음성 주소를 Commons mp3로 교체 (v1 주소는 404)
const STORAGE_KEY = 'addictionary.items.v2';
/** 서버 문장의 단어 정보 (소문자 글자 → 발음기호·음성) */
const META_KEY = 'addictionary.itemMeta.v1';

const useServer = () => hasBackend() && !!getAuthToken();

type SentenceOut = { id: number; text: string; created_at: string };

type Meta = Record<string, { ipa?: string; audioUrl?: string }>;
async function readMeta(): Promise<Meta> {
  try {
    return JSON.parse((await AsyncStorage.getItem(META_KEY)) ?? '{}') as Meta;
  } catch {
    return {};
  }
}

function fromServer(s: SentenceOut, meta: Meta): StudyItem {
  const type = detectType(s.text);
  const m = type === 'word' ? meta[s.text.toLowerCase()] : undefined;
  return {
    id: String(s.id),
    type,
    text: type === 'word' ? s.text.toLowerCase() : s.text,
    ipa: m?.ipa,
    audioUrl: m?.audioUrl,
    // 서버 시각은 UTC인데 Z가 없음
    createdAt: /[zZ]|[+-]dd:?dd$/.test(s.created_at) ? s.created_at : `${s.created_at}Z`,
  };
}

export const MAX_WORDS = 20;
export const MAX_CHARS = 150;

/** 처음 실행 시 보여줄 예시 (시연용) */
const SEED: StudyItem[] = [
  {
    id: 'seed-1',
    type: 'sentence',
    text: 'I think three of them are thirsty.',
    createdAt: '2026-11-15T09:00:00.000Z',
    lastScore: 68,
  },
  {
    id: 'seed-2',
    type: 'word',
    text: 'light',
    ipa: '/laɪt/',
    audioUrl: 'https://upload.wikimedia.org/wikipedia/commons/transcoded/c/cf/En-us-light.ogg/En-us-light.ogg.mp3',
    createdAt: '2026-11-14T09:00:00.000Z',
    lastScore: 54,
  },
  {
    id: 'seed-3',
    type: 'word',
    text: 'think',
    ipa: '/θɪŋk/',
    audioUrl: 'https://upload.wikimedia.org/wikipedia/commons/transcoded/8/80/En-us-think.ogg/En-us-think.ogg.mp3',
    createdAt: '2026-11-13T09:00:00.000Z',
  },
];

async function readAll(): Promise<StudyItem[]> {
  try {
    const raw = await AsyncStorage.getItem(STORAGE_KEY);
    if (raw === null) {
      await writeAll(SEED);
      return SEED;
    }
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as StudyItem[]) : [];
  } catch {
    return [];
  }
}

async function writeAll(items: StudyItem[]) {
  await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(items));
}

/** 최신순 */
export async function listItems(): Promise<StudyItem[]> {
  if (useServer()) {
    const [{ sentences }, meta] = await Promise.all([apiFetch<{ sentences: SentenceOut[] }>('/me/sentences'), readMeta()]);
    return sentences.map((s) => fromServer(s, meta));
  }
  const items = await readAll();
  return [...items].sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}

export function countWords(text: string) {
  const t = text.trim();
  return t ? t.split(/\s+/).length : 0;
}

export function detectType(text: string): StudyItemType {
  return countWords(text) <= 1 ? 'word' : 'sentence';
}

/** 띄어쓰기 정리 (앞뒤 공백 제거, 연속 공백 하나로) */
export function normalizeText(text: string) {
  return text.trim().replace(/\s+/g, ' ');
}

export type NewItem = { text: string; ipa?: string; audioUrl?: string };

export async function addItem(input: NewItem): Promise<StudyItem> {
  const text = normalizeText(input.text);
  const type = detectType(text);
  const items = useServer() ? await listItems() : await readAll();

  const dup = items.find((i) => i.text.toLowerCase() === text.toLowerCase());
  if (dup) throw new Error('이미 추가한 단어·문장이에요.');

  if (useServer()) {
    const saved = await apiFetch<SentenceOut>('/me/sentences', { method: 'POST', body: JSON.stringify({ text }) });
    const meta = await readMeta();
    if (type === 'word' && (input.ipa || input.audioUrl)) {
      meta[text.toLowerCase()] = { ipa: input.ipa, audioUrl: input.audioUrl };
      await AsyncStorage.setItem(META_KEY, JSON.stringify(meta));
    }
    return fromServer(saved, meta);
  }

  const item: StudyItem = {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    type,
    text: type === 'word' ? text.toLowerCase() : text,
    ipa: type === 'word' ? input.ipa : undefined,
    audioUrl: type === 'word' ? input.audioUrl : undefined,
    createdAt: new Date().toISOString(),
  };
  await writeAll([item, ...items]);
  return item;
}

export async function deleteItem(id: string) {
  if (useServer()) {
    await apiFetch(`/me/sentences/${encodeURIComponent(id)}`, { method: 'DELETE' });
    return;
  }
  const items = await readAll();
  await writeAll(items.filter((i) => i.id !== id));
}

/** 모두 지우기 (설정 화면). 예시 데이터도 다시 넣지 않음 */
export async function clearItems() {
  if (useServer()) {
    const items = await listItems();
    await Promise.all(items.map((i) => deleteItem(i.id)));
    return;
  }
  await writeAll([]);
}
