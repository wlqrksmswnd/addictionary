import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';
import { colors, font, spacing, weight } from '../../constants/theme';
import { Icon } from './Icon';

type Props = {
  steps: string[];
  /** 지금 진행 중인 단계 (0부터). steps.length면 모두 완료 */
  current: number;
};

/** 분석 단계 표시 (예: 녹음 올리는 중 → 소리 나누는 중 → 채점 중). 지난 단계는 체크 */
export function LoadingSteps({ steps, current }: Props) {
  return (
    <View style={styles.wrap} accessibilityLiveRegion="polite">
      {steps.map((label, i) => {
        const done = i < current;
        const active = i === current;
        return (
          <View key={label} style={styles.row}>
            <View style={[styles.dot, done && styles.dotDone, active && styles.dotActive]}>
              {done ? (
                <Icon name="check" size={14} color={colors.textOnColor} />
              ) : active ? (
                <ActivityIndicator size="small" color={colors.primary} />
              ) : null}
            </View>
            <Text style={[styles.label, done && styles.labelDone, active && styles.labelActive]}>{label}</Text>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.md },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  dot: {
    width: 28,
    height: 28,
    borderRadius: 14,
    borderWidth: 2,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dotDone: { backgroundColor: colors.good, borderColor: colors.good },
  dotActive: { borderColor: colors.primarySoft },
  label: { fontSize: font.body, fontWeight: weight.bold, color: colors.disabledText },
  labelDone: { color: colors.textSub },
  labelActive: { color: colors.text, fontWeight: weight.heavy },
});
