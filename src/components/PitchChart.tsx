import { useState } from 'react';
import { StyleSheet, Text, View, type LayoutChangeEvent } from 'react-native';
import Svg, { Line, Path } from 'react-native-svg';
import { colors, font, spacing, weight } from '../constants/theme';
import type { PitchPoint } from '../types/api';

type Props = {
  /** 기준 음성(AI 음성 또는 원어민) 억양 곡선 */
  refCurve: PitchPoint[];
  /** 내 억양 곡선. refCurve와 같은 길이, i번째 점끼리 대응(서버가 DTW로 맞춤) */
  userCurve: PitchPoint[];
  refLabel: string;
  height?: number;
};

const PAD = 10;

/**
 * 억양 비교 그래프 — 기준(회색 점선)과 내 억양(보라 실선)을 반음 단위로 겹쳐 그린다.
 * 두 곡선은 서버(/evaluate intonation)가 이미 같은 길이로 맞춰 주므로 가로축은 순서(i)를 쓴다.
 */
export function PitchChart({ refCurve, userCurve, refLabel, height = 140 }: Props) {
  const [width, setWidth] = useState(0);
  const onLayout = (e: LayoutChangeEvent) => setWidth(e.nativeEvent.layout.width);

  const n = Math.min(refCurve.length, userCurve.length);
  const all = [...refCurve.slice(0, n), ...userCurve.slice(0, n)].map((p) => p.semitone);
  const min = all.length ? Math.min(...all) : -1;
  const max = all.length ? Math.max(...all) : 1;
  const span = Math.max(max - min, 2); // 거의 평평해도 너무 확대하지 않게 최소 2반음
  const mid = (max + min) / 2;
  const lo = mid - span / 2 - 0.5;
  const hi = mid + span / 2 + 0.5;

  const innerW = Math.max(width - PAD * 2, 0);
  const innerH = height - PAD * 2;
  const toX = (i: number) => PAD + (n > 1 ? (i / (n - 1)) * innerW : innerW / 2);
  const toY = (st: number) => PAD + innerH * (1 - (st - lo) / (hi - lo));
  const path = (curve: PitchPoint[]) =>
    curve
      .slice(0, n)
      .map((p, i) => `${i === 0 ? 'M' : 'L'}${toX(i).toFixed(1)},${toY(p.semitone).toFixed(1)}`)
      .join(' ');

  const range = (curve: PitchPoint[]) => {
    const v = curve.slice(0, n).map((p) => p.semitone);
    return v.length ? Math.max(...v) - Math.min(...v) : 0;
  };
  const ratio = range(refCurve) > 0 ? range(userCurve) / range(refCurve) : 1;
  const summary =
    ratio < 0.6
      ? '억양이 기준보다 평평해요. 강조할 단어에서 목소리를 더 올려 보세요.'
      : ratio > 1.6
        ? '억양 높낮이가 기준보다 커요. 조금 더 자연스럽게 읽어 보세요.'
        : '억양의 높낮이가 기준과 비슷해요.';

  return (
    <View style={styles.wrap}>
      <View
        style={{ height }}
        onLayout={onLayout}
        accessible
        accessibilityLabel={`억양 비교 그래프. ${refLabel}과 내 억양. ${summary}`}
      >
        {width > 0 && n > 1 ? (
          <Svg width={width} height={height}>
            <Line x1={PAD} x2={width - PAD} y1={toY(mid)} y2={toY(mid)} stroke={colors.border} strokeWidth={1} />
            <Path d={path(refCurve)} stroke={colors.borderDark} strokeWidth={3} strokeDasharray="6 5" fill="none" strokeLinecap="round" />
            <Path d={path(userCurve)} stroke={colors.accentDark} strokeWidth={3} fill="none" strokeLinecap="round" strokeLinejoin="round" />
          </Svg>
        ) : null}
      </View>
      <View style={styles.legend}>
        <View style={styles.legendItem}>
          <View style={[styles.swatch, styles.swatchRef]} />
          <Text style={styles.legendText}>{refLabel}</Text>
        </View>
        <View style={styles.legendItem}>
          <View style={[styles.swatch, { backgroundColor: colors.accentDark }]} />
          <Text style={styles.legendText}>내 억양</Text>
        </View>
      </View>
      <Text style={styles.summary}>{summary}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.sm },
  legend: { flexDirection: 'row', gap: spacing.lg, justifyContent: 'center' },
  legendItem: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  swatch: { width: 18, height: 4, borderRadius: 2 },
  swatchRef: { backgroundColor: colors.borderDark },
  legendText: { fontSize: font.caption, fontWeight: weight.bold, color: colors.textSub },
  summary: { fontSize: font.small, color: colors.text },
});
