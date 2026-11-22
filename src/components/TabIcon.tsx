import Svg, { Circle, Path, Rect } from 'react-native-svg';
import type { MainTabParamList } from '../navigation/types';

type Props = { name: keyof MainTabParamList; color: string; size?: number };

/** 아이콘 라이브러리 없이 쓰는 단순 선형 아이콘 */
export function TabIcon({ name, color, size = 24 }: Props) {
  const common = { stroke: color, strokeWidth: 2, fill: 'none', strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      {name === 'Home' && <Path d="M4 11l8-7 8 7v8a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z" {...common} />}
      {name === 'Library' && (
        <>
          <Rect x={5} y={3} width={14} height={18} rx={2} {...common} />
          <Path d="M9 8h6M9 12h6M9 16h3" {...common} />
        </>
      )}
      {name === 'Game' && (
        <>
          <Rect x={3} y={7} width={18} height={11} rx={4} {...common} />
          <Path d="M8 10.5v4M6 12.5h4" {...common} />
          <Circle cx={15.5} cy={11.5} r={0.6} {...common} />
          <Circle cx={17.5} cy={13.5} r={0.6} {...common} />
        </>
      )}
      {name === 'History' && <Path d="M4 19h16M7 16v-4M12 16V8M17 16v-6" {...common} />}
    </Svg>
  );
}
