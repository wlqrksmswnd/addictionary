/**
 * 우리 백엔드(FastAPI) 공통 요청 함수 — docs/frontend-plan.md 6-1.
 * 서버 주소는 .env.local 의 EXPO_PUBLIC_API_BASE_URL. 비어 있으면 서버 없이 동작(데모·mock).
 */
export const API_BASE_URL = process.env.EXPO_PUBLIC_API_BASE_URL?.replace(/\/+$/, '') || null;

export const hasBackend = !!API_BASE_URL;

const TIMEOUT_MS = 10000;

/** 로그인 후 auth.ts가 설정. 모든 요청에 Authorization 헤더로 붙음 */
let authToken: string | null = null;
export function setAuthToken(token: string | null) {
  authToken = token;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!API_BASE_URL) throw new ApiError(0, '서버 주소가 설정되지 않았어요.');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  let res: Response;
  try {
    res = await fetch(API_BASE_URL + path, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
        ...init.headers,
      },
      signal: controller.signal,
    });
  } catch {
    throw new ApiError(0, '서버에 연결할 수 없어요. 인터넷 연결을 확인해 주세요.');
  } finally {
    clearTimeout(timer);
  }
  if (!res.ok) throw new ApiError(res.status, `서버 오류 (${res.status})`);
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}
