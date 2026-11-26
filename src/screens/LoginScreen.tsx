import { useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Circle, Path, Rect } from 'react-native-svg';
import { LoginCancelledError } from '../api/auth';
import { hasBackend } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import { GradientSurface } from '../components/ui/GradientSurface';
import { Icon, type IconName } from '../components/ui/Icon';
import { colors, DEPTH, enFont, font, radius, spacing, weight } from '../constants/theme';

const FEATURES: { icon: IconName; title: string; sub: string }[] = [
  { icon: 'mic', title: '내 문장으로 발음 검사', sub: '읽고 싶은 문장을 넣으면 소리 단위로 채점' },
  { icon: 'target', title: '한국인이 헷갈리는 소리 집중', sub: 'R/L, F/P, TH, 장단모음…' },
  { icon: 'headphones', title: '게임으로 귀부터 훈련', sub: 'ship / sheep 구별하기' },
];

/**
 * 로그인 / 회원가입 (같은 화면).
 * Google OAuth는 백엔드가 처리 — 처음 로그인하면 서버가 계정을 만든다. (src/api/auth.ts)
 */
export function LoginScreen() {
  const insets = useSafeAreaInsets();
  const { signInWithGoogle, continueAsGuest } = useAuth();
  const [busy, setBusy] = useState<'google' | 'guest' | null>(null);
  const [error, setError] = useState<string | null>(null);

  const onGoogle = async () => {
    setBusy('google');
    setError(null);
    try {
      await signInWithGoogle(); // 성공하면 AuthProvider가 앱 화면으로 바꿈
    } catch (e) {
      if (!(e instanceof LoginCancelledError)) setError(e instanceof Error ? e.message : '로그인하지 못했어요.');
      setBusy(null);
    }
  };

  const onGuest = async () => {
    setBusy('guest');
    await continueAsGuest();
  };

  return (
    <View style={[styles.screen, { paddingTop: insets.top, paddingBottom: insets.bottom + spacing.lg }]}>
      <ScrollView contentContainerStyle={styles.content} bounces={false}>
        <GradientSurface variant="soft" style={styles.hero}>
          <HeroArt />
          <Text style={styles.brand}>addictionary</Text>
          <Text style={styles.tagline}>내 문장으로 하는{'\n'}한국인 맞춤 발음 연습</Text>
        </GradientSurface>

        <View style={styles.features}>
          {FEATURES.map((f) => (
            <View key={f.title} style={styles.feature}>
              <View style={styles.featureIcon}>
                <Icon name={f.icon} size={22} color={colors.primary} />
              </View>
              <View style={styles.flex1}>
                <Text style={styles.featureTitle}>{f.title}</Text>
                <Text style={styles.featureSub}>{f.sub}</Text>
              </View>
            </View>
          ))}
        </View>
      </ScrollView>

      <View style={styles.actions}>
        {!hasBackend ? (
          <Text style={styles.demoNote}>서버 연결 전이라 데모 계정으로 로그인돼요</Text>
        ) : null}

        <GoogleButton onPress={onGoogle} loading={busy === 'google'} disabled={busy !== null} />
        <Text style={styles.signupNote}>처음이면 Google 계정으로 자동 가입돼요</Text>

        {error ? <Text style={styles.error}>{error}</Text> : null}

        <Pressable
          accessibilityRole="button"
          onPress={onGuest}
          disabled={busy !== null}
          style={({ pressed }) => [styles.guestBtn, pressed && styles.pressed]}
        >
          {busy === 'guest' ? (
            <ActivityIndicator color={colors.textSub} />
          ) : (
            <Text style={styles.guestText}>로그인 없이 둘러보기</Text>
          )}
        </Pressable>
        <Text style={styles.guestNote}>둘러보기에서는 기록이 이 기기에만 저장돼요</Text>
      </View>
    </View>
  );
}

/** Google 브랜드 가이드에 맞춘 흰색 버튼 + G 로고 (로고 4색은 Google 지정색이라 토큰 대신 그대로) */
function GoogleButton({ onPress, loading, disabled }: { onPress: () => void; loading: boolean; disabled: boolean }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel="Google로 계속하기" onPress={onPress} disabled={disabled}>
      {({ pressed }) => (
        <View
          style={[
            styles.googleBtn,
            pressed && { borderBottomWidth: 2, marginTop: DEPTH - 2 },
            disabled && !loading && styles.disabled,
          ]}
        >
          {loading ? (
            <ActivityIndicator color={colors.text} />
          ) : (
            <>
              <Svg width={22} height={22} viewBox="0 0 48 48">
                <Path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
                <Path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
                <Path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
                <Path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
              </Svg>
              <Text style={styles.googleText}>Google로 계속하기</Text>
            </>
          )}
        </View>
      )}
    </Pressable>
  );
}

/** 말풍선 + 음파 일러스트 (자체 제작) */
function HeroArt() {
  return (
    <Svg width={132} height={112} viewBox="0 0 132 112">
      <Rect x={8} y={8} width={96} height={72} rx={22} fill={colors.primary} />
      <Path d="M30 80 L24 100 L48 80 Z" fill={colors.primary} />
      <Rect x={8} y={74} width={96} height={6} rx={3} fill={colors.primaryDark} />
      {[0, 1, 2, 3, 4].map((i) => {
        const h = [14, 28, 40, 26, 16][i];
        return <Rect key={i} x={30 + i * 12} y={44 - h / 2} width={7} height={h} rx={3.5} fill={colors.textOnColor} />;
      })}
      <Circle cx={112} cy={24} r={14} fill={colors.yellow} />
      <Path d="M112 15 l2.6 6.4 6.4 2.6 -6.4 2.6 -2.6 6.4 -2.6 -6.4 -6.4 -2.6 6.4 -2.6z" fill={colors.textOnColor} />
    </Svg>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.backgroundTint },
  content: { flexGrow: 1, paddingHorizontal: spacing.xl, paddingTop: spacing.xxl },
  flex1: { flex: 1 },
  hero: { alignItems: 'center', gap: spacing.md, paddingVertical: spacing.xxl },
  brand: { marginTop: spacing.sm, fontSize: font.h1 + 4, fontFamily: enFont.black, color: colors.primary, letterSpacing: -0.5 },
  tagline: { fontSize: font.title, fontWeight: weight.heavy, color: colors.text, textAlign: 'center', lineHeight: 26 },

  features: { marginTop: spacing.xxl, gap: spacing.lg },
  feature: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  featureIcon: {
    width: 44,
    height: 44,
    borderRadius: radius.chip,
    backgroundColor: colors.surface,
    borderWidth: 2,
    borderColor: colors.accentEdgeSoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  featureTitle: { fontSize: font.body + 1, fontWeight: weight.heavy, color: colors.text },
  featureSub: { marginTop: 2, fontSize: font.small, color: colors.textSub },

  actions: { paddingHorizontal: spacing.xl, paddingTop: spacing.lg, gap: spacing.sm },
  demoNote: {
    alignSelf: 'center',
    fontSize: font.caption,
    fontWeight: weight.bold,
    color: colors.fairText,
    backgroundColor: colors.fairSoft,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
    borderRadius: radius.pill,
    overflow: 'hidden',
    marginBottom: spacing.xs,
  },
  googleBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.md,
    minHeight: 56,
    borderRadius: radius.button,
    backgroundColor: colors.surface,
    borderWidth: 2,
    borderColor: colors.border,
    borderBottomWidth: DEPTH,
    borderBottomColor: colors.borderDark,
  },
  googleText: { fontSize: font.body + 1, fontWeight: weight.heavy, color: colors.text },
  disabled: { opacity: 0.5 },
  signupNote: { textAlign: 'center', fontSize: font.small, color: colors.textSub },
  error: { textAlign: 'center', fontSize: font.small, fontWeight: weight.bold, color: colors.poorText },
  guestBtn: { marginTop: spacing.md, minHeight: 44, alignItems: 'center', justifyContent: 'center' },
  guestText: { fontSize: font.body, fontWeight: weight.heavy, color: colors.primaryText },
  guestNote: { textAlign: 'center', fontSize: font.caption, color: colors.textSub },
  pressed: { opacity: 0.6 },
});
