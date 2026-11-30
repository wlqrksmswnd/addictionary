import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { nextSpeed, useSettings } from '../../api/settings';
import { speak, stopSpeaking, TTS_RATE, ttsSourceLabel } from '../../api/tts';
import { colors, font, spacing, weight } from '../../constants/theme';
import { Icon } from './Icon';

type Props = {
  /** 읽어줄 단어·문장 */
  text: string;
  /** 단어의 원어민 음성. 있으면 1배 "듣기"는 이 음성, 없으면 TTS */
  audioUrl?: string;
  /** 말하기 속도 버튼 표시. 끄면 "듣기"는 항상 1배 (목록의 작은 듣기 버튼) */
  showSpeed?: boolean;
  /** 버튼 아래 "원어민 음성 / 기계 음성" 표시 */
  showSource?: boolean;
  size?: number;
  /** 흰 버튼 (브랜드색 배경 위) */
  onColor?: boolean;
  /** 처음 나타날 때 한 번 자동 재생 (게임 문제). 원어민 음성은 불러온 뒤 재생 */
  autoPlay?: boolean;
  /**
   * 속도를 화면이 들고 있을 때 (게임: 문제마다 이 컴포넌트를 새로 만들어도 속도 유지).
   * 생략하면 컴포넌트가 직접 보관 — 설정의 기본 속도에서 시작하고, 설정을 바꾸면 그 값으로 다시 시작.
   */
  rate?: number;
  onRateChange?: (rate: number) => void;
};

/**
 * 듣기 / 말하기 속도 버튼.
 * - 듣기: 지금 속도로 재생. 1배이고 원어민 음성(audioUrl)이 있으면 그것, 아니면 TTS
 *   (원어민 음성을 느리게 틀면 음질이 나빠져서, 1배가 아니면 AI 음성을 그 속도로 만든다)
 * - 속도: 누를 때마다 SPEED_STEPS의 다음 단계로 (재생은 안 함). 시작 단계는 설정의 기본 속도(slowRate)
 */
export function ListenControls({
  text,
  audioUrl,
  showSpeed = true,
  showSource = false,
  size = 44,
  onColor = false,
  autoPlay = false,
  rate,
  onRateChange,
}: Props) {
  const player = useAudioPlayer(audioUrl ?? null);
  const status = useAudioPlayerStatus(player);
  const [ttsPlaying, setTtsPlaying] = useState(false);
  const ownsSpeech = useRef(false);

  // 속도: 화면이 주면 그 값, 아니면 직접 보관 (설정 기본값에서 시작, 설정이 바뀌면 따라감)
  const { slowRate: defaultRate } = useSettings();
  const [ownRate, setOwnRate] = useState(defaultRate);
  useEffect(() => setOwnRate(defaultRate), [defaultRate]);
  const controlled = rate !== undefined && !!onRateChange;
  const speed = !showSpeed ? TTS_RATE.normal : controlled ? rate : ownRate;
  const changeSpeed = () => {
    const next = nextSpeed(speed);
    if (controlled) onRateChange(next);
    else setOwnRate(next);
  };

  // 화면을 떠나면 내가 시작한 TTS만 멈춤
  useEffect(
    () => () => {
      if (ownsSpeech.current) stopSpeaking();
    },
    [],
  );

  const useNative = !!audioUrl && speed === TTS_RATE.normal;

  const playTts = () => {
    if (audioUrl) player.pause();
    ownsSpeech.current = true;
    speak(text, speed, {
      onStart: () => setTtsPlaying(true),
      onEnd: () => {
        ownsSpeech.current = false;
        setTtsPlaying(false);
      },
    });
    setTtsPlaying(true); // 웹에서 onStart가 늦게 오는 경우 대비
  };

  const play = async () => {
    if (!useNative) return playTts();
    stopSpeaking();
    try {
      await player.seekTo(0);
      player.play();
    } catch {
      playTts(); // 원어민 음성 재생 실패 시 TTS로
    }
  };

  // 자동 재생: TTS는 바로, 원어민 음성은 불러오기가 끝난 뒤 한 번만 (웹은 자동 재생이 막히면 조용히 넘어감)
  const autoPlayed = useRef(false);
  useEffect(() => {
    if (!autoPlay || autoPlayed.current) return;
    if (useNative && !status.isLoaded) return;
    autoPlayed.current = true;
    play();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoPlay, useNative, status.isLoaded]);

  const active = status.playing || ttsPlaying;
  const source = useNative ? '원어민 음성' : ttsSourceLabel();

  return (
    <View style={styles.row}>
      <View style={styles.item}>
        <RoundButton size={size} active={active} onColor={onColor} onPress={play} label={`${text} 듣기, ${source}, ${speed}배`}>
          <Icon name="speaker" size={size * 0.5} color={active ? colors.textOnColor : colors.accentDeep} />
        </RoundButton>
        {showSource ? <Text style={[styles.caption, onColor && styles.captionOnColor]}>{source}</Text> : null}
      </View>
      {showSpeed ? (
        <View style={styles.item}>
          <RoundButton size={size} active={false} onColor={onColor} onPress={changeSpeed} label={`말하기 속도 ${speed}배, 눌러서 바꾸기`}>
            <Text style={[styles.speedText, { fontSize: size * 0.28 }]}>{speed}x</Text>
          </RoundButton>
          {showSource ? <Text style={[styles.caption, onColor && styles.captionOnColor]}>속도</Text> : null}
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
  speedText: { fontWeight: weight.heavy, color: colors.accentDeep },
  caption: { fontSize: font.caption - 1, fontWeight: weight.bold, color: colors.textSub },
  captionOnColor: { color: colors.textOnColor, opacity: 0.85 },
});
