import { Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Linking from 'expo-linking';
import * as SecureStore from 'expo-secure-store';
import * as WebBrowser from 'expo-web-browser';
import { API_BASE_URL, apiFetch, ApiError, hasBackend, setAuthToken } from './client';

/**
 * 로그인 = Google OAuth (백엔드가 처리). 회원가입은 따로 없고, 처음 로그인하면 서버가 계정을 만든다.
 *
 * 백엔드와 맞출 흐름 (docs/frontend-plan.md 6-2):
 *  1. 앱이 브라우저로 `GET {API}/auth/google/login?redirect_uri={앱 주소}` 를 연다
 *  2. 서버가 Google 로그인 → 사용자 조회/생성 → `{redirect_uri}?token={JWT}&is_new=1|0` 으로 돌려보냄
 *  3. 앱이 토큰을 기기에 저장하고 `GET {API}/auth/me` 로 사용자 정보를 받음
 *  - 로그아웃 `POST /auth/logout`, 회원 탈퇴 `DELETE /users/me`
 *
 * 서버 주소(EXPO_PUBLIC_API_BASE_URL)가 없으면 데모 계정으로 로그인된다 (시연·개발용).
 */

// 웹에서 로그인 팝업이 돌아왔을 때 창을 닫아 줌 (앱에서는 아무 일도 안 함)
WebBrowser.maybeCompleteAuthSession();

export type AuthProvider = 'google' | 'guest';

export type User = {
  id: string;
  name: string;
  email?: string;
  avatarUrl?: string;
  provider: AuthProvider;
  /** 서버 없이 만든 데모 계정 */
  demo?: boolean;
};

export type Session = { token: string | null; user: User };

const SESSION_KEY = 'addictionary.session.v1';

// ---- 세션 저장 (앱: SecureStore, 웹: AsyncStorage=localStorage) ----
async function writeSession(session: Session | null) {
  const value = session ? JSON.stringify(session) : null;
  if (Platform.OS === 'web') {
    if (value) await AsyncStorage.setItem(SESSION_KEY, value);
    else await AsyncStorage.removeItem(SESSION_KEY);
    return;
  }
  if (value) await SecureStore.setItemAsync(SESSION_KEY, value);
  else await SecureStore.deleteItemAsync(SESSION_KEY);
}

async function readSession(): Promise<Session | null> {
  try {
    const raw = Platform.OS === 'web' ? await AsyncStorage.getItem(SESSION_KEY) : await SecureStore.getItemAsync(SESSION_KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export async function loadSession(): Promise<Session | null> {
  const session = await readSession();
  setAuthToken(session?.token ?? null);
  return session;
}

async function saveSession(session: Session) {
  await writeSession(session);
  setAuthToken(session.token);
  return session;
}

// ---- 로그인 방법 ----
export class LoginCancelledError extends Error {
  constructor() {
    super('로그인을 취소했어요.');
    this.name = 'LoginCancelledError';
  }
}

export async function signInWithGoogle(): Promise<{ session: Session; isNewUser: boolean }> {
  if (!hasBackend) {
    // 서버가 없는 동안: 데모 계정
    await new Promise((r) => setTimeout(r, 500));
    const session = await saveSession({
      token: null,
      user: { id: 'demo-user', name: '데모 사용자', email: 'demo@addictionary.app', provider: 'google', demo: true },
    });
    return { session, isNewUser: false };
  }

  const redirectUri = Linking.createURL('auth/callback');
  const loginUrl = `${API_BASE_URL}/auth/google/login?redirect_uri=${encodeURIComponent(redirectUri)}`;

  const result = await WebBrowser.openAuthSessionAsync(loginUrl, redirectUri);
  if (result.type !== 'success') throw new LoginCancelledError();

  const { queryParams } = Linking.parse(result.url);
  const token = typeof queryParams?.token === 'string' ? queryParams.token : null;
  if (!token) throw new Error('로그인 정보를 받지 못했어요. 다시 시도해 주세요.');

  setAuthToken(token);
  const me = await apiFetch<Omit<User, 'provider'>>('/auth/me');
  const session = await saveSession({ token, user: { ...me, provider: 'google' } });
  return { session, isNewUser: queryParams?.is_new === '1' };
}

export async function continueAsGuest(): Promise<Session> {
  return saveSession({ token: null, user: { id: 'guest', name: '게스트', provider: 'guest' } });
}

export async function signOut(session: Session | null) {
  if (hasBackend && session?.token) {
    await apiFetch('/auth/logout', { method: 'POST' }).catch(() => {}); // 서버 실패해도 기기에서는 로그아웃
  }
  await writeSession(null);
  setAuthToken(null);
}

/** 회원 탈퇴. 서버 계정 삭제 후 기기 세션도 지움 */
export async function deleteAccount(session: Session) {
  if (hasBackend && session.token) {
    try {
      await apiFetch('/users/me', { method: 'DELETE' });
    } catch (e) {
      throw new Error(e instanceof ApiError ? `탈퇴하지 못했어요. ${e.message}` : '탈퇴하지 못했어요.');
    }
  }
  await writeSession(null);
  setAuthToken(null);
}
