import type { ReactNode } from 'react';
import { Pressable, StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import { cardBorder, colors, DEPTH, radius, spacing } from '../../constants/theme';

type Props = {
  children: ReactNode;
  onPress?: () => void;
  style?: StyleProp<ViewStyle>;
  accessibilityLabel?: string;
  /** tint: 옅은 보라 면 + 연보라 테두리 (강조 카드) */
  tone?: 'default' | 'tint';
};

/** 2px 테두리 + 아래 4px 테두리 입체 카드. onPress가 있으면 버튼처럼 눌림 */
export function Card({ children, onPress, style, accessibilityLabel, tone = 'default' }: Props) {
  const toneStyle = tone === 'tint' ? styles.tint : null;
  if (!onPress) return <View style={[styles.card, toneStyle, style]}>{children}</View>;

  return (
    <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel} onPress={onPress}>
      {({ pressed }) => (
        <View
          style={[
            styles.card,
            toneStyle,
            style,
            pressed && { borderBottomWidth: cardBorder.borderWidth, marginTop: DEPTH - cardBorder.borderWidth, backgroundColor: colors.surfaceAlt },
          ]}
        >
          {children}
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    ...cardBorder,
    backgroundColor: colors.surface,
    borderRadius: radius.card,
    padding: spacing.lg,
  },
  tint: { backgroundColor: colors.accentSoft, borderColor: colors.accentEdgeSoft },
});
