import { useEffect, useRef, useState } from 'react';
import { Animated, Easing, Platform, StyleSheet, Text } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors, font, radius, spacing, weight } from '../../constants/theme';

type Props = {
  /** 보여줄 문구. null이면 숨김 */
  message: string | null;
};

const useNativeDriver = Platform.OS !== 'web';

/**
 * 화면 아래에 떠 있는 짧은 안내 ("기록을 지웠어요" 등).
 * 스크롤 위치와 상관없이 항상 보이고, 내용을 밀어내지 않는다.
 * 부모(View, flex: 1) 안 맨 마지막에 둔다. 사라지는 시간은 부모가 message를 null로 바꿔 정함.
 */
export function Toast({ message }: Props) {
  const insets = useSafeAreaInsets();
  const anim = useRef(new Animated.Value(0)).current;
  // 사라지는 동안 마지막 문구 유지
  const [shown, setShown] = useState(message);
  if (message && message !== shown) setShown(message);

  useEffect(() => {
    Animated.timing(anim, {
      toValue: message ? 1 : 0,
      duration: message ? 200 : 160,
      easing: Easing.out(Easing.cubic),
      useNativeDriver,
    }).start(({ finished }) => {
      if (finished && !message) setShown(null);
    });
  }, [message, anim]);

  if (!shown) return null;

  const translateY = anim.interpolate({ inputRange: [0, 1], outputRange: [24, 0] });
  return (
    <Animated.View
      pointerEvents="none"
      accessibilityLiveRegion="polite"
      accessibilityRole="alert"
      style={[styles.toast, { bottom: insets.bottom + spacing.lg, opacity: anim, transform: [{ translateY }] }]}
    >
      <Text style={styles.text}>{shown}</Text>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  toast: {
    position: 'absolute',
    left: spacing.lg,
    right: spacing.lg,
    backgroundColor: colors.text,
    borderRadius: radius.button,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
  },
  text: { fontSize: font.body, fontWeight: weight.bold, color: colors.textOnColor, textAlign: 'center' },
});
