import { useMemo } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { ipaString, pronounce, soundsIn } from '../../api/pronunciation';
import { colors, font, radius, spacing, weight } from '../../constants/theme';
import { SOUND_LABELS, SOUND_ORDER } from '../../constants/sounds';
import type { SoundPairId } from '../../types/api';

type Props = {
  word: string;
  /** CMU 사전에 없을 때 대신 보여줄 표기 (Free Dictionary 저장값) */
  fallbackIpa?: string;
  size?: 'sm' | 'lg';
  /** 목표 소리 태그 표시 여부 */
  showTags?: boolean;
  /** 태그를 누르면 (예: 게임으로 이동) */
  onPressSound?: (sound: SoundPairId) => void;
  /** 이 소리만 강조 (게임 피드백: 이번 문제의 차이만 보이게). 없으면 6가지 목표 소리 모두 */
  only?: SoundPairId;
};

/**
 * CMU 사전 기반 발음기호. 우선 대상 소리(TH, R/L, F/P, V/B, 장단모음, 끝 자음)는 브랜드색 굵게 + 밑줄.
 */
export function PhonemeText({ word, fallbackIpa, size = 'sm', showTags = false, onPressSound, only }: Props) {
  const tokens = useMemo(() => pronounce(word), [word]);
  const big = size === 'lg';

  if (!tokens) {
    if (!fallbackIpa) return null;
    return (
      <View style={styles.fallbackRow}>
        <Text style={[styles.ipa, big && styles.ipaLg, styles.fallback]}>{fallbackIpa}</Text>
        <Text style={styles.fallbackNote}>사전 표기</Text>
      </View>
    );
  }

  const sounds = soundsIn(tokens).sort((a, b) => SOUND_ORDER.indexOf(a) - SOUND_ORDER.indexOf(b));

  return (
    <View style={styles.wrap}>
      <Text style={[styles.ipa, big && styles.ipaLg]} accessibilityLabel={`발음기호 ${ipaString(tokens)}`}>
        <Text style={styles.slash}>/</Text>
        {tokens.map((t, i) => (
          <Text key={i} style={t.sound && (!only || t.sound === only) ? styles.target : undefined}>
            {t.ipa}
          </Text>
        ))}
        <Text style={styles.slash}>/</Text>
      </Text>

      {showTags && sounds.length > 0 ? (
        <View style={styles.tags}>
          {sounds.map((s) =>
            onPressSound ? (
              <Pressable
                key={s}
                accessibilityRole="button"
                accessibilityLabel={`${SOUND_LABELS[s]} 소리 게임으로 연습`}
                onPress={() => onPressSound(s)}
                style={({ pressed }) => [styles.tag, pressed && styles.tagPressed]}
              >
                <Text style={styles.tagText}>{SOUND_LABELS[s]} ›</Text>
              </Pressable>
            ) : (
              <View key={s} style={styles.tag}>
                <Text style={styles.tagText}>{SOUND_LABELS[s]}</Text>
              </View>
            ),
          )}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.sm },
  ipa: { fontSize: font.body, color: colors.textSub, letterSpacing: 0.5 },
  ipaLg: { fontSize: font.h2 },
  slash: { color: colors.borderDark },
  target: { color: colors.primaryText, fontWeight: weight.heavy, textDecorationLine: 'underline' },
  fallbackRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  fallback: { color: colors.textSub },
  fallbackNote: {
    fontSize: font.caption,
    fontWeight: weight.bold,
    color: colors.textSub,
    backgroundColor: colors.surfaceAlt,
    paddingHorizontal: spacing.sm,
    paddingVertical: 1,
    borderRadius: radius.pill,
    overflow: 'hidden',
  },
  tags: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  tag: {
    backgroundColor: colors.primarySoft,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
  },
  tagPressed: { opacity: 0.7 },
  tagText: { fontSize: font.small, fontWeight: weight.heavy, color: colors.primaryText },
});
