import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Animated, Platform, Pressable, StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import { cardBorder, colors, radius, spacing } from '../../constants/theme';
import { tapHaptic } from '../../utils/haptics';

type Props = {
  front: ReactNode;
  back: ReactNode;
  /** 밖에서 앞/뒤를 정하고 싶을 때 (없으면 탭할 때마다 뒤집힘) */
  flipped?: boolean;
  onFlip?: (flipped: boolean) => void;
  minHeight?: number;
  style?: StyleProp<ViewStyle>;
  accessibilityLabel?: string;
};

const useNativeDriver = Platform.OS !== 'web';

/** 탭하면 뒤집히는 플래시카드 (앞: 문장/단어, 뒤: 발음기호·힌트) */
export function FlipCard({ front, back, flipped, onFlip, minHeight = 200, style, accessibilityLabel }: Props) {
  const [inner, setInner] = useState(false);
  const isFlipped = flipped ?? inner;
  const anim = useRef(new Animated.Value(isFlipped ? 1 : 0)).current;

  useEffect(() => {
    Animated.spring(anim, { toValue: isFlipped ? 1 : 0, useNativeDriver, friction: 8, tension: 60 }).start();
  }, [anim, isFlipped]);

  const toggle = () => {
    const next = !isFlipped;
    if (flipped === undefined) setInner(next);
    onFlip?.(next);
  };

  const frontRotate = anim.interpolate({ inputRange: [0, 1], outputRange: ['0deg', '180deg'] });
  const backRotate = anim.interpolate({ inputRange: [0, 1], outputRange: ['180deg', '360deg'] });
  // backfaceVisibility가 안 먹는 환경 대비: 절반 지점에서 투명도로 앞/뒤 전환
  const frontOpacity = anim.interpolate({ inputRange: [0, 0.5, 0.501, 1], outputRange: [1, 1, 0, 0] });
  const backOpacity = anim.interpolate({ inputRange: [0, 0.5, 0.501, 1], outputRange: [0, 0, 1, 1] });

  // 앞/뒷면 안에 듣기 버튼 등이 들어갈 수 있으므로 카드 전체를 Pressable로 감싸지 않는다(버튼 중첩 방지).
  // 각 면 바닥에 뒤집기용 Pressable을 깔고, 내용은 그 위에(box-none) 올린다. 보이는 면만 터치를 받는다.
  const face = (side: 'front' | 'back') => {
    const visible = side === 'front' ? !isFlipped : isFlipped;
    return (
      <Animated.View
        pointerEvents={visible ? 'box-none' : 'none'}
        accessibilityElementsHidden={!visible}
        importantForAccessibility={visible ? 'auto' : 'no-hide-descendants'}
        style={[
          styles.face,
          side === 'back' && styles.back,
          {
            minHeight,
            opacity: side === 'front' ? frontOpacity : backOpacity,
            transform: [{ perspective: 1000 }, { rotateY: side === 'front' ? frontRotate : backRotate }],
          },
        ]}
      >
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={accessibilityLabel ?? '카드 뒤집기'}
          accessibilityHint={isFlipped ? '앞면으로 뒤집기' : '뒷면 보기'}
          onPressIn={tapHaptic}
          onPress={toggle}
          style={styles.flipArea}
        />
        <View pointerEvents="box-none" style={styles.content}>
          {side === 'front' ? front : back}
        </View>
      </Animated.View>
    );
  };

  return (
    <View style={[{ minHeight }, style]}>
      {face('front')}
      {face('back')}
    </View>
  );
}

const styles = StyleSheet.create({
  face: {
    ...cardBorder,
    backgroundColor: colors.surface,
    borderRadius: radius.card + 4,
    padding: spacing.xl,
    alignItems: 'center',
    justifyContent: 'center',
    backfaceVisibility: 'hidden',
  },
  flipArea: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0 },
  content: { alignItems: 'center', justifyContent: 'center' },
  back: {
    position: 'absolute', top: 0, left: 0, right: 0, bottom: 0,
    borderColor: colors.primary,
    borderBottomColor: colors.primaryDark,
  },
});
