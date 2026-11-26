import { StyleSheet, Text, View } from 'react-native';
import { SOUND_LABELS } from '../../constants/sounds';
import { colors, enFont, font, radius, spacing, weight } from '../../constants/theme';
import { TIPS } from '../../data/tips';
import type { SoundPairId } from '../../types/api';
import { Icon } from './Icon';

type Props = {
  sound: SoundPairId;
  /** compact: 요약 한 줄만 / full: 실수·단계·예시 단어까지 */
  variant?: 'compact' | 'full';
};

/** 교정법 카드 (src/data/tips.ts) */
export function TipCard({ sound, variant = 'full' }: Props) {
  const tip = TIPS[sound];
  return (
    <View style={styles.card}>
      <View style={styles.head}>
        <View style={styles.badge}>
          <Icon name="sparkle" size={14} color={colors.primaryText} />
          <Text style={styles.badgeText}>{SOUND_LABELS[sound]} 교정법</Text>
        </View>
      </View>
      <Text style={styles.summary}>{tip.summary}</Text>

      {variant === 'full' ? (
        <>
          <View style={styles.mistake}>
            <Text style={styles.mistakeLabel}>자주 하는 실수</Text>
            <Text style={styles.mistakeText}>{tip.mistake}</Text>
          </View>
          <View style={styles.steps}>
            {tip.steps.map((s, i) => (
              <View key={i} style={styles.step}>
                <View style={styles.stepNum}>
                  <Text style={styles.stepNumText}>{i + 1}</Text>
                </View>
                <Text style={styles.stepText}>{s}</Text>
              </View>
            ))}
          </View>
          <View style={styles.examples}>
            {tip.examples.map((w) => (
              <View key={w} style={styles.example}>
                <Text style={styles.exampleText}>{w}</Text>
              </View>
            ))}
          </View>
        </>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: colors.primarySoft, borderRadius: radius.card, padding: spacing.lg, gap: spacing.md },
  head: { flexDirection: 'row' },
  badge: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  badgeText: { fontSize: font.small, fontWeight: weight.heavy, color: colors.primaryText },
  summary: { fontSize: font.body + 1, lineHeight: 23, fontWeight: weight.heavy, color: colors.text },
  mistake: { backgroundColor: colors.surface, borderRadius: radius.chip, padding: spacing.md, gap: 2 },
  mistakeLabel: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.poorText },
  mistakeText: { fontSize: font.small, lineHeight: 19, color: colors.text },
  steps: { gap: spacing.sm },
  step: { flexDirection: 'row', gap: spacing.sm, alignItems: 'flex-start' },
  stepNum: { width: 22, height: 22, borderRadius: 11, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
  stepNumText: { fontSize: font.caption, fontFamily: enFont.black, color: colors.textOnColor },
  stepText: { flex: 1, fontSize: font.small, lineHeight: 20, color: colors.text },
  examples: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  example: { backgroundColor: colors.surface, borderRadius: radius.pill, paddingHorizontal: spacing.md, paddingVertical: spacing.xs },
  exampleText: { fontSize: font.body, fontFamily: enFont.heavy, color: colors.primaryText },
});
