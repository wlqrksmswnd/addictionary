import { useEffect, useRef } from 'react';
import { Animated, StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import { colors, radius } from '../../constants/theme';

type Props = {
  /** 0~1 */
  value: number;
  color?: string;
  trackColor?: string;
  height?: number;
  style?: StyleProp<ViewStyle>;
};

/** 둥글고 굵은 진행 막대. 값이 바뀌면 부드럽게 채워짐 */
export function ProgressBar({ value, color = colors.primary, trackColor = colors.border, height = 12, style }: Props) {
  const clamped = Math.min(Math.max(value, 0), 1);
  const anim = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    Animated.timing(anim, { toValue: clamped, duration: 600, useNativeDriver: false }).start();
  }, [anim, clamped]);

  const width = anim.interpolate({ inputRange: [0, 1], outputRange: ['0%', '100%'] });

  return (
    <View
      accessibilityRole="progressbar"
      accessibilityValue={{ min: 0, max: 100, now: Math.round(clamped * 100) }}
      style={[styles.track, { height, backgroundColor: trackColor }, style]}
    >
      <Animated.View style={[styles.fill, { width, backgroundColor: color }]}>
        {/* 윗부분 하이라이트로 입체감 */}
        <View style={[styles.shine, { height: Math.max(height / 4, 2), top: height / 5 }]} />
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  track: { width: '100%', borderRadius: radius.pill, overflow: 'hidden' },
  fill: { height: '100%', borderRadius: radius.pill },
  shine: { position: 'absolute', left: 6, right: 6, borderRadius: radius.pill, backgroundColor: 'rgba(255,255,255,0.3)' },
});
