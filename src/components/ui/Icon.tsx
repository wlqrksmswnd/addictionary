import Svg, { Circle, Path } from 'react-native-svg';
import { colors } from '../../constants/theme';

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
  | 'book'
  | 'gear'
  | 'close'
  | 'check'
  | 'heart'
  | 'trophy'
  | 'chart'
  | 'clock'
  | 'bolt'
  | 'user'
  | 'cup'
  | 'plane'
  | 'briefcase'
  | 'chat';

type Props = { name: IconName; size?: number; color: string; accent?: string };

/** 아이콘 라이브러리 없이 쓰는 svg 아이콘 모음 */
export function Icon({ name, size = 24, color, accent }: Props) {
  const stroke = { stroke: color, strokeWidth: 2.4, fill: 'none', strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      {name === 'flame' && (
        <>
          <Path d="M12 2.5c.8 3.2 5.5 5.6 5.5 11a5.5 5.5 0 0 1-11 0c0-3 1.6-4.6 2.6-5.6.3 1.6 1 2.6 2 3 0-3 .2-5.6.9-8.4z" fill={color} />
          <Path d="M12 12.5c.4 1.6 2.6 2.6 2.6 5a2.6 2.6 0 0 1-5.2 0c0-1.4.9-2.4 1.6-3 .1.6.4 1 .8 1.2 0-1.2 0-2.2.2-3.2z" fill={accent ?? colors.flameInner} />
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
      {name === 'gear' && (
        <>
          <Path
            d="M10.3 3.2h3.4l.5 2.3 1.6.9 2.2-.8 1.7 2.9-1.8 1.6v1.8l1.8 1.6-1.7 2.9-2.2-.8-1.6.9-.5 2.3h-3.4l-.5-2.3-1.6-.9-2.2.8-1.7-2.9 1.8-1.6v-1.8L4.3 8.5 6 5.6l2.2.8 1.6-.9z"
            {...stroke}
            strokeWidth={2}
          />
          <Circle cx={12} cy={12} r={2.8} {...stroke} strokeWidth={2} />
        </>
      )}
      {name === 'close' &&<Path d="M6 6l12 12M18 6L6 18" {...stroke} strokeWidth={3} />}
      {name === 'check' && <Path d="M5 12.5l4.5 4.5L19 7.5" {...stroke} strokeWidth={3.2} />}
      {name === 'heart' && (
        <Path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.3a4.3 4.3 0 0 1 7.5 2.5C19.5 15.4 12 20 12 20z" fill={color} />
      )}
      {name === 'trophy' && (
        <>
          <Path d="M7 4h10v5a5 5 0 0 1-10 0z" fill={color} />
          <Path d="M7 6H4.5v1.5A3.5 3.5 0 0 0 8 11M17 6h2.5v1.5A3.5 3.5 0 0 1 16 11M12 14v3M8.5 20h7M9.5 17h5v3h-5z" {...stroke} strokeWidth={2} />
        </>
      )}
      {name === 'chart' && <Path d="M4 19h16M7 16v-4M12 16V8M17 16v-6" {...stroke} strokeWidth={2.6} />}
      {name === 'clock' && (
        <>
          <Circle cx={12} cy={12} r={8.5} {...stroke} />
          <Path d="M12 7.5V12l3 2" {...stroke} />
        </>
      )}
      {name === 'bolt' && <Path d="M13.5 2.5L5 13.5h6l-1 8 8.5-11h-6z" fill={color} stroke={color} strokeWidth={1.2} strokeLinejoin="round" />}
      {name === 'sparkle' &&<Path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" fill={color} />}
      {name === 'user' && (
        <>
          <Circle cx={12} cy={8.5} r={3.8} {...stroke} />
          <Path d="M4.5 20a7.5 7.5 0 0 1 15 0" {...stroke} />
        </>
      )}
      {name === 'cup' && (
        <>
          <Path d="M5 9h11v5.5a4.5 4.5 0 0 1-4.5 4.5h-2A4.5 4.5 0 0 1 5 14.5z" {...stroke} />
          <Path d="M16 10.5h1.5a2.5 2.5 0 0 1 0 5H16M8.5 3.5v2.5M12 3.5v2.5" {...stroke} />
        </>
      )}
      {name === 'plane' && (
        <Path d="M21 15.5l-8-4.5V5a1.5 1.5 0 0 0-3 0v6l-7 4.5v2l7-2.5v3.5L8 20v1.5l3.5-1 3.5 1V20l-2-1.5V15l8 2.5z" fill={color} />
      )}
      {name === 'briefcase' && (
        <>
          <Path d="M4 8h16a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z" {...stroke} />
          <Path d="M9 8V5.5h6V8M3 13h18" {...stroke} />
        </>
      )}
      {name === 'chat' && (
        <Path d="M5 4.5h14a1.5 1.5 0 0 1 1.5 1.5v9a1.5 1.5 0 0 1-1.5 1.5H10l-4.5 3.5v-3.5H5A1.5 1.5 0 0 1 3.5 15V6A1.5 1.5 0 0 1 5 4.5z" {...stroke} />
      )}
    </Svg>
  );
}
