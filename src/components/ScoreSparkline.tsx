import { useState } from 'react';
import { StyleSheet, Text, View, type LayoutChangeEvent } from 'react-native';
import Svg, { Circle, Line, Path } from 'react-native-svg';
import { colors, font, scoreColors, spacing } from '../constants/theme';
import type { ScorePoint } from '../types/api';

type Props = { points: ScorePoint[]; height?: number };

const PAD = 8;

/** 최근 점수 미니 꺾은선 그래프 (0~100 고정 축, 점선 = 80점 기준선) */
export function ScoreSparkline({ points, height = 96 }: Props) {
  const [width, setWidth] = useState(0);
  const onLayout = (e: LayoutChangeEvent) => setWidth(e.nativeEvent.layout.width);

  const innerW = Math.max(width - PAD * 2, 0);
  const innerH = height - PAD * 2;
  const step = points.length > 1 ? innerW / (points.length - 1) : 0;
  // y축: 최저점보다 10점 아래(10단위 내림) ~ 100 → 작은 변화도 보이게
  const minScore = points.length ? Math.min(...points.map((p) => p.score)) : 0;
  const yMin = Math.max(0, Math.floor((minScore - 10) / 10) * 10);
  const toY = (score: number) => PAD + innerH * (1 - (score - yMin) / (100 - yMin));
  const coords = points.map((p, i) => ({
    x: PAD + (points.length > 1 ? i * step : innerW / 2),
    y: toY(p.score),
  }));
  const d = coords.map((c, i) => `${i === 0 ? 'M' : 'L'}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ');
  const last = coords[coords.length - 1];
  const lastColor = scoreColors(points[points.length - 1]?.score ?? 0).fg;
  const y80 = toY(80);

  return (
    <View>
      <View style={{ height }} onLayout={onLayout}>
        {width > 0 && last && (
          <Svg width={width} height={height}>
            <Line x1={PAD} x2={width - PAD} y1={y80} y2={y80} stroke={colors.border} strokeDasharray="4 4" />
            <Path d={d} stroke={colors.primary} strokeWidth={3.5} fill="none" strokeLinejoin="round" strokeLinecap="round" />
            {coords.slice(0, -1).map((c, i) => (
              <Circle key={i} cx={c.x} cy={c.y} r={2.5} fill={colors.primary} />
            ))}
            <Circle cx={last.x} cy={last.y} r={9} fill={lastColor} opacity={0.15} />
            <Circle cx={last.x} cy={last.y} r={5} fill={lastColor} />
          </Svg>
        )}
      </View>
      <View style={styles.axis}>
        <Text style={styles.axisText}>{formatDate(points[0]?.date)}</Text>
        <Text style={styles.axisText}>{formatDate(points[points.length - 1]?.date)}</Text>
      </View>
    </View>
  );
}

function formatDate(iso?: string) {
  if (!iso) return '';
  const [, m, d] = iso.split('-');
  return `${Number(m)}/${Number(d)}`;
}

const styles = StyleSheet.create({
  axis: { flexDirection: 'row', justifyContent: 'space-between', paddingHorizontal: PAD, marginTop: spacing.xs },
  axisText: { fontSize: font.caption, color: colors.textSub },
});
