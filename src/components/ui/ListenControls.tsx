import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { useSettings } from '../../api/settings';
import { speak, stopSpeaking, TTS_RATE, TTS_SOURCE_LABEL } from '../../api/tts';
import { colors, DEPTH, font, spacing, weight } from '../../constants/theme';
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
};

type Playing = 'normal' | 'slow' | null;

/**
 * 듣기 / 느리게 버튼.
 * - 듣기: 원어민 음성(audioUrl)이 있으면 그것, 없거나 문장이면 기기 TTS
 * - 느리게: 항상 TTS (설정의 slowRate배) — 원어민 음성을 느리게 틀면 음질이 나빠짐
 */
export function ListenControls({ text, audioUrl, showSlow = true, showSource = false, size = 44, onColor = false, autoPlay = false }: Props) {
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

  const playTts = (mode: 'normal' | 'slow') => {
    if (audioUrl) player.pause();
    ownsSpeech.current = true;
    speak(text, mode === 'slow' ? slowRate : TTS_RATE.normal, {
      onStart: () => setTtsPlaying(mode),
      onEnd: () => {
        ownsSpeech.current = false;
        setTtsPlaying(null);
      },
    });
    setTtsPlaying(mode); // 웹에서 onStart가 늦게 오는 경우 대비
  };

  const playNormal = async () => {
    if (!audioUrl) return playTts('normal');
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
  const source = audioUrl ? '원어민 음성' : TTS_SOURCE_LABEL;

  return (
    <View style={styles.row}>
      <View style={styles.item}>
        <RoundButton size={size} active={normalActive} onColor={onColor} onPress={playNormal} label={`${text} 듣기, ${source}`}>
          <Icon name="speaker" size={size * 0.5} color={normalActive ? colors.textOnColor : colors.accentDark} />
        </RoundButton>
        {showSource ? <Text style={[styles.caption, onColor && styles.captionOnColor]}>{source}</Text> : null}
      </View>
      {showSlow ? (
        <View style={styles.item}>
          <RoundButton
            size={size}
            active={ttsPlaying === 'slow'}
            onColor={onColor}
            onPress={() => playTts('slow')}
            label={`${text} 느리게 듣기, ${TTS_SOURCE_LABEL}`}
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
  const face = active ? colors.accentDark : onColor ? colors.surface : colors.accentSoft;
  const edge = active ? colors.accentDeep : onColor ? colors.primaryEdgeOnWhite : colors.accentEdgeSoft;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} hitSlop={6}>
      {({ pressed }) => (
        <View
          style={[
            styles.btn,
            {
              width: size,
              height: size,
              borderRadius: size / 2,
              backgroundColor: face,
              borderBottomColor: edge,
              borderBottomWidth: pressed ? 0 : DEPTH - 1,
              marginTop: pressed ? DEPTH - 1 : 0,
            },
          ]}
        >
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
  slowText: { fontWeight: weight.heavy, color: colors.accentDark },
  caption: { fontSize: font.caption - 1, fontWeight: weight.bold, color: colors.textSub },
  captionOnColor: { color: colors.textOnColor, opacity: 0.85 },
});
