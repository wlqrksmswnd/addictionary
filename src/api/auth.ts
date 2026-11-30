import { Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import * as SecureStore from 'expo-secure-store';
import { apiFetch, ApiError, hasBackend, setAuthToken } from './client';

/**
 * 로그인 = Google 로그인 → 백엔드 `POST /auth/login` (backend/docs/api_schema.md 11절).
 * 회원가입은 따로 없고, 처음 로그인하면 서버가 계정을 만든다.
 *
 *  1. 앱이 기기의 Google 로그인(@react-native-google-signin)으로 **ID 토큰**을 받는다
 *     - ID 토큰의 대상(aud)은 EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID (웹 OAuth 클라이언트). 서버 GOOGLE_CLIENT_IDS 에도 같은 ID가 있어야 함
 *     - Android OAuth 클라이언트(패키지 com.addictionary.app + APK 서명 SHA-1)가 Google Cloud에 등록돼 있어야 함
 *  2. `POST /auth/login {provider:'google', id_token}` → 서버 전용 토큰(access_token, 7일) + user
 *  3. 이후 모든 요청에 `Authorization: Bearer {access_token}`. 만료(401)되면 다시 로그인
 *  - 서버에 로그아웃·내 정보 API는 없음: 로그아웃은 기기에서 토큰을 지우고, 사용자 정보는 로그인 응답을 저장
 *  - 회원 탈퇴 `DELETE /me`
 *
 * Google 로그인은 네이티브 모듈이라 **APK에서만** 동작한다.
 * 개발 모드(Expo Go)·웹에서는 Google 로그인을 쓸 수 없으면 데모 계정으로 로그인된다.
 * APK(릴리스)에서는 데모로 넘어가지 않고 오류를 보여 준다 — 서버 주소·웹 클라이언트 ID가 빌드에 빠졌는지 확인.
 */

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

const WEB_CLIENT_ID = process.env.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID?.trim() || '';

type GoogleModule = typeof import('@react-native-google-signin/google-signin');
let google: GoogleModule | null | undefined;

/** Expo Go·웹에는 네이티브 모듈이 없어서 불러오기만 해도 오류가 남 → 필요할 때 시도 */
function loadGoogle(): GoogleModule | null {
  if (google !== undefined) return google;
  if (Platform.OS === 'web' || !WEB_CLIENT_ID) return (google = null);
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const mod = require('@react-native-google-signin/google-signin') as GoogleModule;
    mod.GoogleSignin.configure({ webClientId: WEB_CLIENT_ID });
    google = mod;
  } catch {
    google = null;
  }
  return google;
}

/** 실제 Google 로그인을 쓸 수 있는지 */
export function canUseGoogleSignIn() {
  return hasBackend() && !!loadGoogle();
}

/** 데모 계정은 개발 모드(Expo Go)·웹에서만. 릴리스 APK는 실제 Google 로그인만 */
const DEMO_LOGIN_ALLOWED = __DEV__ || Platform.OS === 'web';

/** Google 버튼을 누르면 데모 계정으로 로그인되는지 (로그인 화면 안내용) */
export function willUseDemoLogin() {
  return DEMO_LOGIN_ALLOWED && !canUseGoogleSignIn();
}

type LoginResponse = {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
  user: { id: number; nickname: string; email: string | null; provider: 'google' };
  is_new_user: boolean;
};

async function signInDemo() {
  await new Promise((r) => setTimeout(r, 500));
  const session = await saveSession({
    token: null,
    user: { id: 'demo-user', name: '데모 사용자', email: 'demo@addictionary.app', provider: 'google', demo: true },
  });
  return { session, isNewUser: false };
}

export async function signInWithGoogle(): Promise<{ session: Session; isNewUser: boolean }> {
  const mod = hasBackend() ? loadGoogle() : null;
  if (!mod) {
    if (DEMO_LOGIN_ALLOWED) return signInDemo();
    console.warn('[auth] Google 로그인 불가 — 서버 주소 있음:', hasBackend(), '웹 클라이언트 ID 있음:', !!WEB_CLIENT_ID);
    throw new Error('지금은 Google 로그인을 쓸 수 없어요. 앱을 최신 버전으로 다시 설치해 주세요.');
  }
  const { GoogleSignin, isErrorWithCode, statusCodes } = mod;

  let idToken: string | null = null;
  let photo: string | undefined;
  try {
    await GoogleSignin.hasPlayServices({ showPlayServicesUpdateDialog: true });
    const res = await GoogleSignin.signIn();
    if (res.type !== 'success') throw new LoginCancelledError();
    idToken = res.data.idToken;
    photo = res.data.user.photo ?? undefined;
  } catch (e) {
    if (e instanceof LoginCancelledError) throw e;
    if (isErrorWithCode(e) && (e.code === statusCodes.SIGN_IN_CANCELLED || e.code === statusCodes.IN_PROGRESS)) {
      throw new LoginCancelledError();
    }
    const code = isErrorWithCode(e) ? e.code : null;
    console.warn('[auth] Google 로그인 실패:', code ?? e);
    if (code === statusCodes.PLAY_SERVICES_NOT_AVAILABLE) throw new Error('이 기기에서 Google Play 서비스를 쓸 수 없어요.');
    // 코드를 함께 보여 줌 — DEVELOPER_ERROR(10)는 Google Cloud의 Android 클라이언트(패키지·SHA-1) 등록 문제
    throw new Error(`Google 로그인에 실패했어요. 잠시 후 다시 시도해 주세요.${code ? ` (${code})` : ''}`);
  }
  if (!idToken) throw new Error('Google 로그인 정보를 받지 못했어요. 다시 시도해 주세요.');

  let login: LoginResponse;
  try {
    login = await apiFetch<LoginResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ provider: 'google', id_token: idToken }),
    });
  } catch (e) {
    await GoogleSignin.signOut().catch(() => {});
    if (e instanceof ApiError && e.code === 'auth_not_configured') throw new Error('서버에 로그인 설정이 아직 없어요.');
    throw e;
  }

  const session = await saveSession({
    token: login.access_token,
    user: {
      id: String(login.user.id),
      name: login.user.nickname,
      email: login.user.email ?? undefined,
      avatarUrl: photo,
      provider: 'google',
    },
  });
  return { session, isNewUser: login.is_new_user };
}

export async function continueAsGuest(): Promise<Session> {
  return saveSession({ token: null, user: { id: 'guest', name: '게스트', provider: 'guest' } });
}

export async function signOut(_session: Session | null) {
  // 서버에 로그아웃 API가 없음 → 기기 토큰만 지움. 다음 로그인 때 계정을 다시 고를 수 있게 Google 쪽도 로그아웃
  await loadGoogle()?.GoogleSignin.signOut().catch(() => {});
  await writeSession(null);
  setAuthToken(null);
}

/** 회원 탈퇴. 서버 계정(문장·기록 모두) 삭제 후 기기 세션도 지움 */
export async function deleteAccount(session: Session) {
  if (hasBackend() && session.token) {
    try {
      await apiFetch('/me', { method: 'DELETE' });
    } catch (e) {
      throw new Error(e instanceof ApiError ? `탈퇴하지 못했어요. ${e.message}` : '탈퇴하지 못했어요.');
    }
  }
  await loadGoogle()?.GoogleSignin.revokeAccess().catch(() => {});
  await writeSession(null);
  setAuthToken(null);
}
