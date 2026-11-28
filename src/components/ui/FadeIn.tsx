import { useEffect, useRef, type ReactNode } from 'react';
import { Animated, Platform, type StyleProp, type ViewStyle } from 'react-native';

type Props = {
  children: ReactNode;
  /** 순서 (index × 70ms 늦게 시작) */
  index?: number;
  style?: StyleProp<ViewStyle>;
};

const useNativeDriver = Platform.OS !== 'web';

/** 처음 나타날 때 한 번만 아래에서 살짝 올라오며 나타남 */
export function FadeIn({ children, index = 0, style }: Props) {
  const anim = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    Animated.timing(anim, { toValue: 1, duration: 320, delay: index * 70, useNativeDriver }).start();
  }, [anim, index]);

  const translateY = anim.interpolate({ inputRange: [0, 1], outputRange: [12, 0] });
  return <Animated.View style={[style, { opacity: anim, transform: [{ translateY }] }]}>{children}</Animated.View>;
}
