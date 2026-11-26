import { useEffect, useRef } from 'react';
import { Animated, Platform, StyleSheet, Text, View } from 'react-native';
import { colors, enFont, font, radius, spacing, weight } from '../../constants/theme';
import { Icon, type IconName } from './Icon';
import { useCountUp } from './useCountUp';

export type CelebrationStat = {
  icon: IconName;
  label: string;
  value: number;
  /** 숫자 뒤 단위 (%, 개, 초) */
  unit?: string;
  color: string;
  soft: string;
};

type Props = {
  title: string;
  subtitle?: string;
  stats: CelebrationStat[];
};

const useNativeDriver = Platform.OS !== 'web';

/** 완료 축하 화면 본문: 튀어나오는 트로피 + 제목 + 통계 카드(카운트업). 버튼은 화면에서 아래에 둔다 */
export function CelebrationView({ title, subtitle, stats }: Props) {
  const pop = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    Animated.spring(pop, { toValue: 1, useNativeDriver, friction: 4, tension: 80 }).start();
  }, [pop]);

  const scale = pop.interpolate({ inputRange: [0, 1], outputRange: [0.3, 1] });
  const rotate = pop.interpolate({ inputRange: [0, 1], outputRange: ['-20deg', '0deg'] });

  return (
    <View style={styles.wrap}>
      <Animated.View style={[styles.trophy, { transform: [{ scale }, { rotate }] }]}>
        <Icon name="trophy" size={72} color={colors.yellow} />
        <View style={[styles.sparkle, styles.sparkleL]}>
          <Icon name="sparkle" size={22} color={colors.primary} />
        </View>
        <View style={[styles.sparkle, styles.sparkleR]}>
          <Icon name="sparkle" size={16} color={colors.accent} />
        </View>
      </Animated.View>
      <Text style={styles.title}>{title}</Text>
      {subtitle ? <Text style={styles.subtitle}>{subtitle}</Text> : null}
      <View style={styles.stats}>
        {stats.map((s, i) => (
          <StatBox key={s.label} stat={s} delay={300 + i * 150} />
        ))}
      </View>
    </View>
  );
}

function StatBox({ stat, delay }: { stat: CelebrationStat; delay: number }) {
  const { value } = useCountUp(stat.value, 800, delay);
  return (
    <View style={[styles.stat, { borderColor: stat.color }]} accessible accessibilityLabel={`${stat.label} ${stat.value}${stat.unit ?? ''}`}>
      <View style={[styles.statHead, { backgroundColor: stat.color }]}>
        <Text style={styles.statLabel}>{stat.label}</Text>
      </View>
      <View style={[styles.statBody, { backgroundColor: stat.soft }]}>
        <Icon name={stat.icon} size={18} color={stat.color} />
        <Text style={[styles.statValue, { color: colors.text }]}>
          {value}
          {stat.unit ? <Text style={styles.statUnit}>{stat.unit}</Text> : null}
        </Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: 'center', gap: spacing.sm },
  trophy: {
    width: 140,
    height: 140,
    borderRadius: 70,
    backgroundColor: colors.yellowSoft,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.md,
  },
  sparkle: { position: 'absolute' },
  sparkleL: { top: 14, left: 10 },
  sparkleR: { bottom: 22, right: 14 },
  title: { fontSize: font.h1, fontWeight: weight.heavy, color: colors.text, textAlign: 'center' },
  subtitle: { fontSize: font.body, color: colors.textSub, textAlign: 'center' },
  stats: { flexDirection: 'row', gap: spacing.sm, marginTop: spacing.lg, alignSelf: 'stretch' },
  stat: { flex: 1, borderWidth: 2, borderRadius: radius.chip + 2, overflow: 'hidden' },
  statHead: { paddingVertical: spacing.xs, alignItems: 'center' },
  statLabel: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.textOnColor },
  statBody: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: spacing.xs, paddingVertical: spacing.md },
  statValue: { fontSize: font.h2, fontFamily: enFont.black },
  statUnit: { fontSize: font.small, fontFamily: enFont.bold },
});
