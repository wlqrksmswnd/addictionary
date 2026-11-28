import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Animated, Easing, Platform, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors, font, spacing, weight } from '../../constants/theme';
import { feedbackHaptic } from '../../utils/haptics';
import { Button3D } from './Button3D';
import { Icon } from './Icon';

export type FeedbackKind = 'correct' | 'wrong' | 'info';

type Props = {
  visible: boolean;
  kind: FeedbackKind;
  title: string;
  body?: string;
  /** 본문 아래 추가 내용 (듣기 버튼 등) */
  children?: ReactNode;
  actionTitle?: string;
  onContinue: () => void;
};

const KIND = {
  correct: { bg: colors.goodSoft, fg: colors.good, text: colors.goodText, icon: 'check', button: 'good' },
  wrong: { bg: colors.poorSoft, fg: colors.poor, text: colors.poorText, icon: 'close', button: 'poor' },
  info: { bg: colors.primarySoft, fg: colors.primary, text: colors.primaryText, icon: 'sparkle', button: 'primary' },
} as const;

const useNativeDriver = Platform.OS !== 'web';
const RETENTION = { top: 400, bottom: 400, left: 100, right: 100 };

/**
 * 정답/오답 피드백 바. 화면 아래에서 올라와 하단 버튼 영역을 덮는다.
 * 부모(View, flex: 1) 안 맨 마지막에 두면 됨. 나타날 때 진동.
 */
export function FeedbackSheet({ visible, kind, title, body, children, actionTitle = '계속', onContinue }: Props) {
  const insets = useSafeAreaInsets();
  const anim = useRef(new Animated.Value(0)).current;
  const [mounted, setMounted] = useState(visible);

  // 내려가는 동안에는 마지막으로 보여준 내용을 그대로 유지 (부모가 다음 문제로 넘어가도 내용이 바뀌지 않게)
  const live = { kind, title, body, children, actionTitle };
  const shown = useRef(live);
  if (visible) shown.current = live;
  const c = shown.current;

  useEffect(() => {
    if (visible) {
      setMounted(true);
      feedbackHaptic(shown.current.kind);
      // 출렁이는 spring은 1초 가까이 움직여서, 그 사이 누르면 터치가 취소됨 → 짧고 멈추는 timing
      Animated.timing(anim, { toValue: 1, duration: 200, easing: Easing.out(Easing.cubic), useNativeDriver }).start();
    } else {
      Animated.timing(anim, { toValue: 0, duration: 180, useNativeDriver }).start(({ finished }) => {
        if (finished) setMounted(false);
      });
    }
  }, [visible, anim]);

  if (!mounted) return null;

  const k = KIND[c.kind];
  const translateY = anim.interpolate({ inputRange: [0, 1], outputRange: [320, 0] });

  return (
    <Animated.View
      accessibilityLiveRegion="polite"
      // 내려가는 중에는 터치를 아래 화면으로 통과시켜 두 번 눌림 방지
      pointerEvents={visible ? 'auto' : 'none'}
      style={[styles.sheet, { backgroundColor: k.bg, paddingBottom: insets.bottom + spacing.lg, transform: [{ translateY }] }]}
    >
      <View style={styles.head}>
        <View style={[styles.iconCircle, { backgroundColor: k.fg }]}>
          <Icon name={k.icon} size={22} color={colors.textOnColor} />
        </View>
        <Text style={[styles.title, { color: k.text }]}>{c.title}</Text>
      </View>
      {c.body ? <Text style={[styles.body, { color: k.text }]}>{c.body}</Text> : null}
      {c.children}
      <Button3D
        title={c.actionTitle}
        variant={k.button}
        size="lg"
        onPress={visible ? onContinue : undefined}
        // 시트가 움직이는 중에 눌러도 손가락이 버튼 밖으로 벗어난 걸로 처리되지 않게
        pressRetentionOffset={RETENTION}
        style={styles.action}
      />
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  sheet: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.xl,
    gap: spacing.sm,
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
  },
  head: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  iconCircle: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center' },
  title: { flex: 1, fontSize: font.h2, fontWeight: weight.heavy },
  body: { fontSize: font.body, lineHeight: 22, fontWeight: weight.bold },
  action: { marginTop: spacing.md },
});
