import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import * as auth from '../api/auth';
import type { Session } from '../api/auth';
import { setUnauthorizedHandler } from '../api/client';

type AuthState =
  | { status: 'loading'; session: null }
  | { status: 'signedOut'; session: null }
  | { status: 'signedIn'; session: Session };

type AuthContextValue = AuthState & {
  signInWithGoogle: () => Promise<{ isNewUser: boolean }>;
  continueAsGuest: () => Promise<void>;
  signOut: () => Promise<void>;
  deleteAccount: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

/** 로그인 상태를 앱 전체에 제공. 로그인 여부에 따라 RootNavigator가 로그인 화면/앱 화면을 고른다 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: 'loading', session: null });

  useEffect(() => {
    auth.loadSession().then((session) =>
      setState(session ? { status: 'signedIn', session } : { status: 'signedOut', session: null }),
    );
  }, []);

  // 서버 토큰이 만료되면(401) 기기 세션을 지우고 로그인 화면으로
  useEffect(() => {
    setUnauthorizedHandler(() => {
      auth.signOut(null).finally(() => setState({ status: 'signedOut', session: null }));
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  const signInWithGoogle = useCallback(async () => {
    const { session, isNewUser } = await auth.signInWithGoogle();
    setState({ status: 'signedIn', session });
    return { isNewUser };
  }, []);

  const continueAsGuest = useCallback(async () => {
    const session = await auth.continueAsGuest();
    setState({ status: 'signedIn', session });
  }, []);

  const signOut = useCallback(async () => {
    await auth.signOut(state.session);
    setState({ status: 'signedOut', session: null });
  }, [state.session]);

  const deleteAccount = useCallback(async () => {
    if (!state.session) return;
    await auth.deleteAccount(state.session);
    setState({ status: 'signedOut', session: null });
  }, [state.session]);

  const value = useMemo(
    () => ({ ...state, signInWithGoogle, continueAsGuest, signOut, deleteAccount }),
    [state, signInWithGoogle, continueAsGuest, signOut, deleteAccount],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth는 AuthProvider 안에서만 쓸 수 있어요.');
  return ctx;
}
