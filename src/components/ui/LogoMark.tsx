import Svg, { G, Path, Rect } from 'react-native-svg';
import { colors } from '../../constants/theme';

/**
 * addictionary 로고 — "말하는 사전": 펼친 사전의 왼쪽 면이 말풍선이 되고, 소리 막대가 올라옴.
 * assets/logo/logo-mark.svg와 같은 모양. 좌표는 100×100 칸 기준(아래 LOGO_SHAPES).
 * raised면 아래 4px 진한 테두리(입체 버튼과 같은 언어).
 */
export const LOGO_SHAPES = {
  /** 왼쪽 면(흰색) — 말풍선 */
  pageLeft: 'M48 30 Q34 22 18 27 L18 68 Q34 63 48 71 Z',
  /** 오른쪽 면(옅은 보라) — 사전 */
  pageRight: 'M48 30 Q62 22 78 27 L78 68 Q62 63 48 71 Z',
  /** 말풍선 꼬리 */
  tail: 'M24 66 L18 82 L36 68 Z',
  /** 소리 막대 (x, y, h) — 너비 5 */
  bars: [
    [25, 43, 12],
    [33, 38, 22],
    [41, 44, 11],
  ],
  /** 사전 글줄 (x, y, w) — 높이 4 */
  lines: [
    [54, 40, 16],
    [54, 48, 12],
    [54, 56, 14],
  ],
  /** 모양 전체를 칸 가운데로 */
  offset: [2, -2],
} as const;

type Props = {
  size?: number;
  /** 아래 진한 테두리로 입체감 (로그인처럼 크게 쓸 때) */
  raised?: boolean;
  accessibilityLabel?: string;
};

export function LogoMark({ size = 32, raised = false, accessibilityLabel = 'addictionary' }: Props) {
  const depth = raised ? 4 : 0;
  const h = 100 + depth;
  const [dx, dy] = LOGO_SHAPES.offset;
  return (
    <Svg
      width={size}
      height={(size * h) / 100}
      viewBox={`0 0 100 ${h}`}
      accessible
      accessibilityRole="image"
      accessibilityLabel={accessibilityLabel}
    >
      {raised ? <Rect x={0} y={depth} width={100} height={100} rx={26} fill={colors.primaryDark} /> : null}
      <Rect x={0} y={0} width={100} height={100} rx={26} fill={colors.primary} />
      <G transform={`translate(${dx} ${dy})`}>
        <Path d={LOGO_SHAPES.pageLeft} fill={colors.textOnColor} />
        <Path d={LOGO_SHAPES.pageRight} fill={colors.primarySoft} />
        <Path d={LOGO_SHAPES.tail} fill={colors.textOnColor} />
        {LOGO_SHAPES.bars.map(([x, y, bh]) => (
          <Rect key={x} x={x} y={y} width={5} height={bh} rx={2.5} fill={colors.primary} />
        ))}
        {LOGO_SHAPES.lines.map(([x, y, w]) => (
          <Rect key={y} x={x} y={y} width={w} height={4} rx={2} fill={colors.lilac} />
        ))}
      </G>
    </Svg>
  );
}
