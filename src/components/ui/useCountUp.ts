import { useEffect, useRef, useState } from 'react';
import { Animated, Easing } from 'react-native';

/**
 * 0 → target 숫자 카운트업. 표시용 정수(value)와 0~1 진행 애니메이션(progress)을 함께 준다.
 * progress는 svg 호 채우기 등에 쓰고, value는 Text에 쓴다.
 */
export function useCountUp(target: number, duration = 900, delay = 0) {
  const progress = useRef(new Animated.Value(0)).current;
  const [value, setValue] = useState(0);

  useEffect(() => {
    progress.setValue(0);
    const id = progress.addListener(({ value: v }) => setValue(Math.round(v * target)));
    const anim = Animated.timing(progress, {
      toValue: 1,
      duration,
      delay,
      easing: Easing.out(Easing.cubic),
      useNativeDriver: false, // 리스너로 숫자를 읽어야 해서 JS 드라이버
    });
    anim.start();
    return () => {
      anim.stop();
      progress.removeListener(id);
    };
  }, [progress, target, duration, delay]);

  return { value, progress };
}
