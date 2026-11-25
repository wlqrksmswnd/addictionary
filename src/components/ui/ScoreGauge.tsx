import { Animated, StyleSheet, Text, View } from 'react-native';
import Svg, { Circle } from 'react-native-svg';
import { colors, enFont, font, radius, scoreColors, spacing, weight } from '../../constants/theme';
import { useCountUp } from './useCountUp';

const AnimatedCircle = Animated.createAnimatedComponent(Circle);

type Props = {
  /** 0~100. null이면 점수 없음(참고 결과) */
  score: number | null;
  size?: number;
  /** 참고 결과 (커스텀 문장 PCC 기준 미달) → 회색 + 배지 */
  isReference?: boolean;
  /** 점수 아래 문구 (예: "좋아요!") */
  caption?: string;
};

const STROKE = 14;

/** 원형 점수 게이지: 0 → 점수로 카운트업하며 호가 채워짐. 색은 점수 3단계 */
export function ScoreGauge({ score, size = 180, isReference = false, caption }: Props) {
  const target = score ?? 0;
  const { value, progress } = useCountUp(target, 1000, 150);
  const r = (size - STROKE) / 2;
  const circumference = 2 * Math.PI * r;
  const c = isReference || score === null ? { fg: colors.borderDark, text: colors.textSub } : scoreColors(target);
  const dashOffset = progress.interpolate({
    inputRange: [0, 1],
    outputRange: [circumference, circumference * (1 - target / 100)],
  });

  return (
    <View style={styles.wrap} accessible accessibilityLabel={score === null ? '점수 없음' : `${target}점${isReference ? ', 참고 결과' : ''}`}>
      <View style={{ width: size, height: size }}>
        <Svg width={size} height={size} style={{ transform: [{ rotate: '-90deg' }] }}>
          <Circle cx={size / 2} cy={size / 2} r={r} stroke={colors.border} strokeWidth={STROKE} fill="none" />
          <AnimatedCircle
            cx={size / 2}
            cy={size / 2}
            r={r}
            stroke={c.fg}
            strokeWidth={STROKE}
            strokeLinecap="round"
            fill="none"
            strokeDasharray={`${circumference} ${circumference}`}
            strokeDashoffset={dashOffset}
          />
        </Svg>
        <View style={styles.center} pointerEvents="none">
          <Text style={[styles.score, { color: c.text, fontSize: size * 0.3 }]}>{score === null ? '–' : value}</Text>
          <Text style={styles.unit}>점</Text>
        </View>
      </View>
      {isReference ? (
        <View style={styles.refBadge}>
          <Text style={styles.refText}>참고 결과</Text>
        </View>
      ) : null}
      {caption ? <Text style={[styles.caption, { color: c.text }]}>{caption}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: 'center', gap: spacing.sm },
  center: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, alignItems: 'center', justifyContent: 'center' },
  score: { fontFamily: enFont.black },
  unit: { marginTop: -4, fontSize: font.body, fontWeight: weight.bold, color: colors.textSub },
  refBadge: { backgroundColor: colors.surfaceAlt, borderRadius: radius.pill, paddingHorizontal: spacing.md, paddingVertical: spacing.xs },
  refText: { fontSize: font.small, fontWeight: weight.heavy, color: colors.textSub },
  caption: { fontSize: font.title, fontWeight: weight.heavy },
});
