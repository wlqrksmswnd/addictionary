import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { stopSpeaking } from '../../api/tts';
import { colors, font, radius, spacing, weight } from '../../constants/theme';
import { tapHaptic } from '../../utils/haptics';
import { Icon } from './Icon';

/** 내 녹음 다시 듣기 (녹음 파일 uri) */
export function MyVoiceButton({ uri, label = '내 녹음 듣기' }: { uri: string; label?: string }) {
  const player = useAudioPlayer(uri);
  const status = useAudioPlayerStatus(player);

  const play = async () => {
    stopSpeaking();
    if (status.playing) {
      player.pause();
      return;
    }
    try {
      await player.seekTo(0);
      player.play();
    } catch {
      // 재생 실패는 무시
    }
  };

  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPressIn={tapHaptic} onPress={play}>
      {({ pressed }) => (
        <View style={[styles.btn, status.playing && styles.playing, pressed && styles.pressed]}>
          <Icon name={status.playing ? 'close' : 'mic'} size={18} color={status.playing ? colors.textOnColor : colors.poorText} />
          <Text style={[styles.text, status.playing && styles.textPlaying]}>{status.playing ? '멈추기' : label}</Text>
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  btn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    alignSelf: 'center',
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.sm,
    borderRadius: radius.pill,
    backgroundColor: colors.poorSoft,
  },
  playing: { backgroundColor: colors.poor },
  pressed: { opacity: 0.7 },
  text: { fontSize: font.small, fontWeight: weight.heavy, color: colors.poorText },
  textPlaying: { color: colors.textOnColor },
});
