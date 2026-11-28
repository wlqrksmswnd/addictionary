import type { ReactNode } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { font, radius, spacing, weight } from '../../constants/theme';

type Props = {
  icon: ReactNode;
  value: string;
  color: string;
  accessibilityLabel: string;
};

/** 상단 상태 표시 (연속 학습 일수, 오늘 목표 등) */
export function StatPill({ icon, value, color, accessibilityLabel }: Props) {
  return (
    <View accessible accessibilityLabel={accessibilityLabel} style={styles.pill}>
      {icon}
      <Text style={[styles.value, { color }]}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  pill: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs, paddingHorizontal: spacing.sm, paddingVertical: spacing.xs, borderRadius: radius.pill },
  value: { fontSize: font.body + 1, fontWeight: weight.heavy },
});
