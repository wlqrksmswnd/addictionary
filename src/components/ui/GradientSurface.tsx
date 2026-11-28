import { useId, type ReactNode } from 'react';
import { StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import Svg, { Circle, Defs, LinearGradient, Rect, Stop } from 'react-native-svg';
import { colors, DEPTH, gradients, radius as radii, spacing } from '../../constants/theme';

type Variant = 'hero' | 'soft';

type Props = {
  children: ReactNode;
  /** hero: 진한 보라 그라데이션(흰 글자) / soft: 아주 옅은 보라 그라데이션(진한 글자) */
  variant?: Variant;
  style?: StyleProp<ViewStyle>;
  /** 모서리 둥글기 (기본 카드보다 조금 더 둥글게) */
  radius?: number;
  /** 아래 테두리 입체감 (기본 켜짐) */
  raised?: boolean;
};

type Dot = { color: string; opacity: number };

/** 장식 원 3개: [오른쪽 위 큰 원, 작은 원, 왼쪽 아래 원] — 서브 컬러(연보라·중간 보라)를 여기서 보여줌 */
const LOOK: Record<Variant, { stops: readonly string[]; edge: string; dots: [Dot, Dot, Dot] }> = {
  hero: {
    stops: gradients.hero,
    edge: colors.accentDeep,
    dots: [
      { color: colors.violet, opacity: 0.55 },
      { color: colors.lilac, opacity: 0.35 },
      { color: colors.deepViolet, opacity: 0.7 },
    ],
  },
  soft: {
    stops: gradients.soft,
    edge: colors.accentEdgeSoft,
    dots: [
      { color: colors.lilac, opacity: 0.35 },
      { color: colors.violet, opacity: 0.18 },
      { color: colors.lilac, opacity: 0.45 },
    ],
  },
};

/**
 * 보라 그라데이션 면 + 옅은 원 장식. 홈·학습·카테고리 등 화면 맨 위 강조 영역에 쓴다.
 * react-native-svg로 그려서 추가 패키지 없이 Android·iOS·웹에서 같게 보임.
 */
export function GradientSurface({ children, variant = 'hero', style, radius = radii.card + 4, raised = true }: Props) {
  const look = LOOK[variant];
  // svg id에는 영문·숫자만 (useId의 ':' 제거)
  const id = `g${useId().replace(/[^A-Za-z0-9]/g, '')}`;
  const last = look.stops.length - 1;

  // 배치 속성(방향·정렬·간격)은 안쪽 내용 View로, 나머지(여백·크기 등)는 바깥 면으로.
  // 내용을 View로 감싸야 웹에서도 svg 내용이 배경(절대 위치) 위에 그려짐.
  const { flexDirection, flexWrap, alignItems, justifyContent, gap, rowGap, columnGap, ...outer } = StyleSheet.flatten(style) ?? {};
  const inner = { flexDirection, flexWrap, alignItems, justifyContent, gap, rowGap, columnGap };

  return (
    <View
      style={[
        styles.wrap,
        { borderRadius: radius, borderBottomColor: look.edge, borderBottomWidth: raised ? DEPTH : 0 },
        variant === 'soft' && styles.softBorder,
        outer,
      ]}
    >
      <Svg style={StyleSheet.absoluteFill} width="100%" height="100%" preserveAspectRatio="none">
        <Defs>
          {/* 오른쪽 위(밝음) → 왼쪽 아래(진함) */}
          <LinearGradient id={id} x1="1" y1="0" x2="0" y2="1">
            {look.stops.map((c, i) => (
              <Stop key={c} offset={i / last} stopColor={c} />
            ))}
          </LinearGradient>
        </Defs>
        <Rect x="0" y="0" width="100%" height="100%" fill={`url(#${id})`} />
      </Svg>
      {/* 장식 원 — 크기는 고정 px, 위치는 모서리 기준 */}
      <View pointerEvents="none" style={[styles.dot, styles.dotTopRight, { backgroundColor: look.dots[0].color, opacity: look.dots[0].opacity }]} />
      <View pointerEvents="none" style={[styles.dotSmall, { backgroundColor: look.dots[1].color, opacity: look.dots[1].opacity }]} />
      <View pointerEvents="none" style={[styles.dotBottom, { backgroundColor: look.dots[2].color, opacity: look.dots[2].opacity }]} />
      <View style={inner}>{children}</View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { overflow: 'hidden', padding: spacing.xl, backgroundColor: colors.primary },
  softBorder: { borderWidth: 2, borderColor: colors.accentEdgeSoft, backgroundColor: colors.accentSoft },
  dot: { position: 'absolute', width: 180, height: 180, borderRadius: 90 },
  dotTopRight: { top: -70, right: -50 },
  dotSmall: { position: 'absolute', width: 56, height: 56, borderRadius: 28, top: 28, right: 92 },
  dotBottom: { position: 'absolute', width: 120, height: 120, borderRadius: 60, bottom: -60, left: -30 },
});
