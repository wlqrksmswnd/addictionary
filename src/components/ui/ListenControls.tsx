import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { nextGameSpeed, useSettings } from '../../api/settings';
import { speak, stopSpeaking, TTS_RATE, ttsSourceLabel } from '../../api/tts';
import { colors, font, spacing, weight } from '../../constants/theme';
import { Icon } from './Icon';

type Props = {
  /** 읽어줄 단어·문장 */
  text: string;
  /** 단어의 원어민 음성. 있으면 "듣기"는 이 음성, 없으면 TTS */
  audioUrl?: string;
  /** "느리게"(TTS 느린 속도) 버튼 표시 */
  showSlow?: boolean;
  /** 버튼 아래 "원어민 음성 / 기계 음성" 표시 */
  showSource?: boolean;
  size?: number;
  /** 흰 버튼 (브랜드색 배경 위) */
  onColor?: boolean;
  /** 처음 나타날 때 한 번 자동 재생 (게임 문제). 원어민 음성은 불러온 뒤 재생 */
  autoPlay?: boolean;
  /**
   * 게임용 속도 단계. 주면 "느리게" 대신 속도 버튼이 나오고, 누를 때마다 onRateChange(다음 단계)만 부른다(재생 안 함).
   * "듣기"는 이 속도로 재생. 문제가 바뀌어도 속도가 유지되게 값은 화면이 들고 있는다.
   */
  rate?: number;
  onRateChange?: (rate: number) => void;
};

type Playing = 'normal' | 'slow' | null;

/**
 * 듣기 / 느리게 버튼.
 * - 듣기: 원어민 음성(audioUrl)이 있으면 그것, 없거나 문장이면 기기 TTS
 * - 느리게: 항상 TTS (설정의 slowRate배) — 원어민 음성을 느리게 틀면 음질이 나빠짐
 * - rate를 주면(게임) 듣기는 그 속도로 재생하고, 두 번째 버튼은 속도 단계 전환 버튼이 된다.
 *   1배가 아니면 원어민 음성 대신 AI 음성을 그 속도로 재생
 */
export function ListenControls({
  text,
  audioUrl,
  showSlow = true,
  showSource = false,
  size = 44,
  onColor = false,
  autoPlay = false,
  rate,
  onRateChange,
}: Props) {
  const player = useAudioPlayer(audioUrl ?? null);
  const status = useAudioPlayerStatus(player);
  const [ttsPlaying, setTtsPlaying] = useState<Playing>(null);
  const ownsSpeech = useRef(false);
  const { slowRate } = useSettings(); // 설정 화면에서 바꾸는 느리게 속도

  // 화면을 떠나면 내가 시작한 TTS만 멈춤
  useEffect(
    () => () => {
      if (ownsSpeech.current) stopSpeaking();
    },
    [],
  );

  const listenRate = rate ?? TTS_RATE.normal; // "듣기" 버튼 속도
  // 원어민 음성은 1배일 때만 (느리게 틀면 음질이 나빠짐)
  const useNative = !!audioUrl && listenRate === TTS_RATE.normal;

  const playTts = (mode: 'normal' | 'slow') => {
    if (audioUrl) player.pause();
    ownsSpeech.current = true;
    speak(text, mode === 'slow' ? slowRate : listenRate, {
      onStart: () => setTtsPlaying(mode),
      onEnd: () => {
        ownsSpeech.current = false;
        setTtsPlaying(null);
      },
    });
    setTtsPlaying(mode); // 웹에서 onStart가 늦게 오는 경우 대비
  };

  const playNormal = async () => {
    if (!useNative) return playTts('normal');
    stopSpeaking();
    try {
      await player.seekTo(0);
      player.play();
    } catch {
      playTts('normal'); // 원어민 음성 재생 실패 시 TTS로
    }
  };

  // 자동 재생: TTS는 바로, 원어민 음성은 불러오기가 끝난 뒤 한 번만 (웹은 자동 재생이 막히면 조용히 넘어감)
  const autoPlayed = useRef(false);
  useEffect(() => {
    if (!autoPlay || autoPlayed.current) return;
    if (audioUrl && !status.isLoaded) return;
    autoPlayed.current = true;
    playNormal();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoPlay, audioUrl, status.isLoaded]);

  const normalActive = status.playing || ttsPlaying === 'normal';
  const source = useNative ? '원어민 음성' : ttsSourceLabel();
  const speedMode = rate !== undefined && !!onRateChange;

  return (
    <View style={styles.row}>
      <View style={styles.item}>
        <RoundButton size={size} active={normalActive} onColor={onColor} onPress={playNormal} label={`${text} 듣기, ${source}`}>
          <Icon name="speaker" size={size * 0.5} color={normalActive ? colors.textOnColor : colors.accentDeep} />
        </RoundButton>
        {showSource ? <Text style={[styles.caption, onColor && styles.captionOnColor]}>{source}</Text> : null}
      </View>
      {speedMode ? (
        <View style={styles.item}>
          <RoundButton
            size={size}
            active={false}
            onColor={onColor}
            onPress={() => onRateChange(nextGameSpeed(rate))}
            label={`말하기 속도 ${rate}배, 눌러서 바꾸기`}
          >
            <Text style={[styles.slowText, { fontSize: size * 0.28 }]}>{rate}x</Text>
          </RoundButton>
          {showSource ? <Text style={[styles.caption, onColor && styles.captionOnColor]}>속도</Text> : null}
        </View>
      ) : showSlow ? (
        <View style={styles.item}>
          <RoundButton
            size={size}
            active={ttsPlaying === 'slow'}
            onColor={onColor}
            onPress={() => playTts('slow')}
            label={`${text} 느리게 듣기, ${ttsSourceLabel()}`}
          >
            <Text style={[styles.slowText, { fontSize: size * 0.28 }, ttsPlaying === 'slow' && { color: colors.textOnColor }]}>
              {slowRate}x
            </Text>
          </RoundButton>
          {showSource ? <Text style={[styles.caption, onColor && styles.captionOnColor]}>느리게</Text> : null}
        </View>
      ) : null}
    </View>
  );
}

function RoundButton({
  size,
  active,
  onColor,
  onPress,
  label,
  children,
}: {
  size: number;
  active: boolean;
  onColor: boolean;
  onPress: () => void;
  label: string;
  children: ReactNode;
}) {
  // 평평한 원 (아래 진한 테두리 없음). 누르면 면 색만 한 단계 진해짐.
  // 글자·아이콘은 accentDeep — 기본 면(#DCD0FA) 대비 5.4:1
  const face = (pressed: boolean) =>
    active
      ? pressed ? colors.accentDeep : colors.accentDark
      : onColor
        ? pressed ? colors.primarySoft : colors.surface
        : pressed ? colors.lilac : colors.primaryEdgeOnWhite;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} hitSlop={6}>
      {({ pressed }) => (
        <View style={[styles.btn, { width: size, height: size, borderRadius: size / 2, backgroundColor: face(pressed) }]}>
          {children}
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.sm },
  item: { alignItems: 'center', gap: spacing.xs },
  btn: { alignItems: 'center', justifyContent: 'center' },
  slowText: { fontWeight: weight.heavy, color: colors.accentDeep },
  caption: { fontSize: font.caption - 1, fontWeight: weight.bold, color: colors.textSub },
  captionOnColor: { color: colors.textOnColor, opacity: 0.85 },
});
