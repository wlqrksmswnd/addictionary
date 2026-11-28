import { useEffect, useRef } from 'react';
import { ActivityIndicator, Animated, Easing, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, DEPTH, enFont, font, spacing, weight } from '../../constants/theme';
import { tapHaptic } from '../../utils/haptics';
import { Icon } from './Icon';

export type RecordState = 'idle' | 'recording' | 'analyzing' | 'done';

type Props = {
  state: RecordState;
  onPress?: () => void;
  /** 녹음 중 소리 크기 0~1 (있으면 파동 크기에 반영) */
  level?: number;
  /** 녹음 경과 시간 */
  elapsedMs?: number;
  /** 최대 녹음 길이 (타이머 표시용) */
  maxMs?: number;
  size?: number;
};

const useNativeDriver = Platform.OS !== 'web';

const LABEL: Record<RecordState, string> = {
  idle: '눌러서 녹음',
  recording: '다 읽었으면 눌러서 끝내기',
  analyzing: '분석하는 중…',
  done: '다시 녹음하려면 누르기',
};

/**
 * 큰 원형 마이크 버튼 (모양만). 실제 녹음은 2.2에서 expo-audio + useRecorder 훅으로 연결.
 * idle: 브랜드색 / recording: 빨강 + 퍼지는 파동 + 타이머 / analyzing: 회색 + 로딩 / done: 초록 체크
 */
export function RecordButton({ state, onPress, level, elapsedMs = 0, maxMs = 15000, size = 96 }: Props) {
  const pulse = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    if (state !== 'recording') {
      pulse.stopAnimation();
      pulse.setValue(0);
      return;
    }
    const loop = Animated.loop(
      Animated.timing(pulse, { toValue: 1, duration: 1400, easing: Easing.out(Easing.quad), useNativeDriver }),
    );
    loop.start();
    return () => loop.stop();
  }, [state, pulse]);

  const face =
    state === 'recording'
      ? { bg: colors.poor, edge: colors.poorDark }
      : state === 'analyzing'
        ? { bg: colors.disabled, edge: colors.disabledDark }
        : state === 'done'
          ? { bg: colors.good, edge: colors.goodDark }
          : { bg: colors.primary, edge: colors.primaryDark };

  const extra = level !== undefined ? 0.15 + level * 0.35 : 0.45;
  const ringScale = pulse.interpolate({ inputRange: [0, 1], outputRange: [1, 1 + extra] });
  const ringOpacity = pulse.interpolate({ inputRange: [0, 1], outputRange: [0.45, 0] });
  const seconds = Math.floor(elapsedMs / 1000);

  return (
    <View style={styles.wrap}>
      <View style={{ width: size * 1.6, height: size * 1.6, alignItems: 'center', justifyContent: 'center' }}>
        {state === 'recording' ? (
          <Animated.View
            pointerEvents="none"
            style={[
              styles.ring,
              { width: size, height: size, borderRadius: size / 2, opacity: ringOpacity, transform: [{ scale: ringScale }] },
            ]}
          />
        ) : null}
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={LABEL[state]}
          accessibilityState={{ disabled: state === 'analyzing', busy: state === 'analyzing' }}
          disabled={state === 'analyzing' || !onPress}
          onPressIn={tapHaptic}
          onPress={onPress}
        >
          {({ pressed }) => (
            <View
              style={[
                styles.btn,
                {
                  width: size,
                  height: size,
                  borderRadius: size / 2,
                  backgroundColor: face.bg,
                  borderBottomColor: face.edge,
                  borderBottomWidth: pressed ? 0 : DEPTH + 2,
                  marginTop: pressed ? DEPTH + 2 : 0,
                },
              ]}
            >
              {state === 'analyzing' ? (
                <ActivityIndicator color={colors.textSub} size="large" />
              ) : state === 'recording' ? (
                <View style={[styles.stop, { width: size * 0.3, height: size * 0.3 }]} />
              ) : (
                <Icon name={state === 'done' ? 'check' : 'mic'} size={size * 0.45} color={colors.textOnColor} />
              )}
            </View>
          )}
        </Pressable>
      </View>
      {state === 'recording' ? (
        <Text style={styles.timer}>
          0:{String(seconds).padStart(2, '0')} <Text style={styles.timerMax}>/ 0:{String(Math.floor(maxMs / 1000)).padStart(2, '0')}</Text>
        </Text>
      ) : null}
      <Text style={[styles.label, state === 'recording' && { color: colors.poorText }]}>{LABEL[state]}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: 'center', gap: spacing.xs },
  ring: { position: 'absolute', backgroundColor: colors.poor },
  btn: { alignItems: 'center', justifyContent: 'center' },
  stop: { borderRadius: 6, backgroundColor: colors.textOnColor },
  timer: { fontSize: font.title, fontFamily: enFont.black, color: colors.poorText },
  timerMax: { fontSize: font.small, fontFamily: enFont.bold, color: colors.textSub },
  label: { fontSize: font.body, fontWeight: weight.heavy, color: colors.textSub },
});
