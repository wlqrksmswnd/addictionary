import { useState } from 'react';
import { StyleSheet, Text, View, type LayoutChangeEvent } from 'react-native';
import Svg, { Circle, Line, Path, Text as SvgText } from 'react-native-svg';
import { colors, font, scoreColors, spacing, weight } from '../constants/theme';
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
  const first = points[0];
  const lastPoint = points[points.length - 1];
  const summary = first && lastPoint
    ? `최근 ${points.length}일 듣기 정답률 그래프, ${formatDate(first.date)} ${first.score}%에서 ${formatDate(lastPoint.date)} ${lastPoint.score}%. 목표는 80%`
    : '듣기 정답률 그래프';

  return (
    <View accessible accessibilityLabel={summary}>
      <View style={{ height }} onLayout={onLayout}>
        {width > 0 && last && (
          <Svg width={width} height={height}>
            <Line x1={PAD} x2={width - PAD} y1={y80} y2={y80} stroke={colors.borderDark} strokeDasharray="4 4" />
            {/* 점선 이름 — 선 바로 위 왼쪽 (오른쪽 끝은 최근 점이 80% 근처일 때 겹침) */}
            <SvgText
              x={PAD + 14}
              y={y80 - 5}
              textAnchor="start"
              fontSize={font.tiny}
              fontWeight={weight.heavy}
              fill={colors.textSub}
            >
              목표 80%
            </SvgText>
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
        {/* 점이 5개 이상이면 가운데 날짜도 (선 가운데와 위치가 맞음) */}
        {points.length >= 5 && points.length % 2 === 1 ? (
          <Text style={styles.axisText}>{formatDate(points[(points.length - 1) / 2]?.date)}</Text>
        ) : null}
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
