import Svg, { Circle, Path } from 'react-native-svg';

export type IconName =
  | 'flame'
  | 'target'
  | 'chevronRight'
  | 'mic'
  | 'headphones'
  | 'sparkle'
  | 'speaker'
  | 'plus'
  | 'trash'
  | 'book';

type Props = { name: IconName; size?: number; color: string; accent?: string };

/** 아이콘 라이브러리 없이 쓰는 svg 아이콘 모음 */
export function Icon({ name, size = 24, color, accent }: Props) {
  const stroke = { stroke: color, strokeWidth: 2.4, fill: 'none', strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      {name === 'flame' && (
        <>
          <Path d="M12 2.5c.8 3.2 5.5 5.6 5.5 11a5.5 5.5 0 0 1-11 0c0-3 1.6-4.6 2.6-5.6.3 1.6 1 2.6 2 3 0-3 .2-5.6.9-8.4z" fill={color} />
          <Path d="M12 12.5c.4 1.6 2.6 2.6 2.6 5a2.6 2.6 0 0 1-5.2 0c0-1.4.9-2.4 1.6-3 .1.6.4 1 .8 1.2 0-1.2 0-2.2.2-3.2z" fill={accent ?? '#FFF1C2'} />
        </>
      )}
      {name === 'target' && (
        <>
          <Circle cx={12} cy={12} r={9} {...stroke} />
          <Circle cx={12} cy={12} r={5} {...stroke} />
          <Circle cx={12} cy={12} r={1.6} fill={color} />
        </>
      )}
      {name === 'chevronRight' && <Path d="M9 5l7 7-7 7" {...stroke} strokeWidth={3} />}
      {name === 'mic' && (
        <>
          <Path d="M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3z" fill={color} />
          <Path d="M6 11a6 6 0 0 0 12 0M12 17v4M9 21h6" {...stroke} />
        </>
      )}
      {name === 'headphones' && (
        <>
          <Path d="M4 15v-3a8 8 0 0 1 16 0v3" {...stroke} />
          <Path d="M4 14h3v6H5a1 1 0 0 1-1-1zM20 14h-3v6h2a1 1 0 0 0 1-1z" fill={color} stroke={color} strokeWidth={1.5} strokeLinejoin="round" />
        </>
      )}
      {name === 'speaker' && (
        <>
          <Path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z" fill={color} stroke={color} strokeWidth={1.5} strokeLinejoin="round" />
          <Path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11" {...stroke} />
        </>
      )}
      {name === 'plus' && <Path d="M12 5v14M5 12h14" {...stroke} strokeWidth={3.2} />}
      {name === 'trash' && <Path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 12.5h9l1-12.5M10 11v5M14 11v5" {...stroke} strokeWidth={2} />}
      {name === 'book' && (
        <>
          <Path d="M4 5.5A1.5 1.5 0 0 1 5.5 4H11v15H5.5A1.5 1.5 0 0 0 4 20.5z" {...stroke} />
          <Path d="M20 5.5A1.5 1.5 0 0 0 18.5 4H13v15h5.5a1.5 1.5 0 0 1 1.5 1.5z" {...stroke} />
        </>
      )}
      {name === 'sparkle' &&<Path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" fill={color} />}
    </Svg>
  );
}
