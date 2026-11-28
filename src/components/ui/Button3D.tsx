import type { ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View, type Insets, type StyleProp, type ViewStyle } from 'react-native';
import { colors, DEPTH, font, radius, spacing, weight } from '../../constants/theme';
import { tapHaptic } from '../../utils/haptics';

export type Button3DVariant = 'primary' | 'secondary' | 'white' | 'accent' | 'good' | 'poor';

type Props = {
  title: string;
  subtitle?: string;
  onPress?: () => void;
  variant?: Button3DVariant;
  size?: 'md' | 'lg';
  icon?: ReactNode;
  disabled?: boolean;
  style?: StyleProp<ViewStyle>;
  accessibilityLabel?: string;
  /** 누른 채 손가락(또는 버튼)이 이만큼 벗어나도 취소하지 않음 */
  pressRetentionOffset?: Insets;
};

const PALETTE: Record<Button3DVariant, { face: string; edge: string; text: string; border?: string }> = {
  primary: { face: colors.primary, edge: colors.primaryDark, text: colors.textOnColor },
  secondary: { face: colors.surface, edge: colors.borderDark, text: colors.primaryText, border: colors.border },
  white: { face: colors.surface, edge: colors.primaryEdgeOnWhite, text: colors.primaryText },
  // 보조 버튼: 진보라 면(흰 글자 6.0:1) — 주 버튼(primary)보다 진한 보라로 구분
  accent: { face: colors.accentDark, edge: colors.accentDeep, text: colors.textOnColor },
  good: { face: colors.good, edge: colors.goodDark, text: colors.textOnColor },
  poor: { face: colors.poor, edge: colors.poorDark, text: colors.textOnColor },
};

/**
 * 두툼한 입체 버튼. 아래 테두리(edge)가 두께 역할을 하고,
 * 누르면 테두리를 없애고 그만큼 marginTop을 줘서 "내려앉는" 효과 (전체 높이는 그대로).
 */
export function Button3D({
  title,
  subtitle,
  onPress,
  variant = 'primary',
  size = 'md',
  icon,
  disabled,
  style,
  accessibilityLabel,
  pressRetentionOffset,
}: Props) {
  const p = disabled
    ? { face: colors.disabled, edge: colors.disabledDark, text: colors.disabledText, border: undefined }
    : PALETTE[variant];

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel ?? title}
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      onPressIn={tapHaptic}
      pressRetentionOffset={pressRetentionOffset}
      style={style}
    >
      {({ pressed }) => (
        <View
          style={[
            styles.face,
            size === 'lg' && styles.lg,
            {
              backgroundColor: p.face,
              borderBottomColor: p.edge,
              borderBottomWidth: pressed ? 0 : DEPTH,
              marginTop: pressed ? DEPTH : 0,
            },
            p.border ? { borderWidth: 2, borderColor: p.border, borderBottomColor: p.edge } : null,
          ]}
        >
          {icon ? <View style={styles.icon}>{icon}</View> : null}
          <View style={styles.labels}>
            <Text style={[styles.title, size === 'lg' && styles.titleLg, { color: p.text }]}>{title}</Text>
            {subtitle ? <Text style={[styles.subtitle, { color: p.text }]}>{subtitle}</Text> : null}
          </View>
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  face: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: radius.button,
    paddingVertical: spacing.md + 2,
    paddingHorizontal: spacing.lg,
    gap: spacing.sm,
  },
  lg: { paddingVertical: spacing.lg + 2 },
  icon: { alignItems: 'center', justifyContent: 'center' },
  labels: { alignItems: 'center' },
  title: { fontSize: font.body + 1, fontWeight: weight.heavy, letterSpacing: 0.3 },
  titleLg: { fontSize: font.title },
  subtitle: { marginTop: 2, fontSize: font.caption, fontWeight: weight.bold, opacity: 0.85 },
});
