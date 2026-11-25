import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Animated, Platform, StyleSheet, Text, View } from 'react-native';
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

/**
 * 정답/오답 피드백 바. 화면 아래에서 올라와 하단 버튼 영역을 덮는다.
 * 부모(View, flex: 1) 안 맨 마지막에 두면 됨. 나타날 때 진동.
 */
export function FeedbackSheet({ visible, kind, title, body, children, actionTitle = '계속', onContinue }: Props) {
  const insets = useSafeAreaInsets();
  const anim = useRef(new Animated.Value(0)).current;
  const [mounted, setMounted] = useState(visible);

  useEffect(() => {
    if (visible) {
      setMounted(true);
      feedbackHaptic(kind);
      Animated.spring(anim, { toValue: 1, useNativeDriver, damping: 18, stiffness: 180 }).start();
    } else {
      Animated.timing(anim, { toValue: 0, duration: 180, useNativeDriver }).start(({ finished }) => {
        if (finished) setMounted(false);
      });
    }
  }, [visible, kind, anim]);

  if (!mounted) return null;

  const k = KIND[kind];
  const translateY = anim.interpolate({ inputRange: [0, 1], outputRange: [320, 0] });

  return (
    <Animated.View
      accessibilityLiveRegion="polite"
      style={[styles.sheet, { backgroundColor: k.bg, paddingBottom: insets.bottom + spacing.lg, transform: [{ translateY }] }]}
    >
      <View style={styles.head}>
        <View style={[styles.iconCircle, { backgroundColor: k.fg }]}>
          <Icon name={k.icon} size={22} color={colors.textOnColor} />
        </View>
        <Text style={[styles.title, { color: k.text }]}>{title}</Text>
      </View>
      {body ? <Text style={[styles.body, { color: k.text }]}>{body}</Text> : null}
      {children}
      <Button3D title={actionTitle} variant={k.button} size="lg" onPress={onContinue} style={styles.action} />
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
