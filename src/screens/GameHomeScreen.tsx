import { useCallback, useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import type { BottomTabScreenProps } from '@react-navigation/bottom-tabs';
import { listHistory, onHistoryChange, soundStats, type SoundStat } from '../api/history';
import { Card } from '../components/ui/Card';
import { GradientSurface } from '../components/ui/GradientSurface';
import { Icon } from '../components/ui/Icon';
import { ModeTile } from '../components/ui/ModeTile';
import { ProgressBar } from '../components/ui/ProgressBar';
import { SOUND_LABELS, SOUND_ORDER } from '../constants/sounds';
import { colors, enFont, font, radius, scoreColors, spacing, weight } from '../constants/theme';
import { MINIMAL_PAIRS, QUESTIONS_PER_GAME } from '../data/minimalPairs';
import type { MainTabParamList } from '../navigation/types';
import type { SoundPairId } from '../types/api';

/** 2.6 게임 홈 — 모드 선택 + 소리별 세트 카드 (클래스카드식) */
export function GameHomeScreen({ route }: BottomTabScreenProps<MainTabParamList, 'Game'>) {
  const navigation = useNavigation();
  const highlight = route.params?.pair;
  const [stats, setStats] = useState<Map<SoundPairId, SoundStat>>(new Map());

  const load = useCallback(async () => {
    const entries = await listHistory();
    setStats(new Map(soundStats(entries).map((s) => [s.sound, s])));
  }, []);

  useEffect(() => {
    load();
    return onHistoryChange(load);
  }, [load]);

  const start = (sound: SoundPairId | 'MIXED') => navigation.navigate('GameListen', { sound });

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <GradientSurface variant="soft" style={styles.intro}>
      <Text style={styles.title}>귀로 먼저 구별해 봐요</Text>
      <Text style={styles.sub}>한 소리만 다른 두 단어 중 들린 것을 골라요. 한 판에 {QUESTIONS_PER_GAME}문제.</Text>

      <View style={styles.modes}>
        <ModeTile
          style={styles.flex1}
          icon="headphones"
          tone="accent"
          title="듣고 고르기"
          subtitle={highlight ? `${SOUND_LABELS[highlight]} 바로 시작` : '섞어서 시작'}
          badge="추천"
          onPress={() => start(highlight ?? 'MIXED')}
        />
        <ModeTile style={styles.flex1} icon="mic" title="말하고 맞히기" subtitle="AI 채점 준비 중" locked />
      </View>
      </GradientSurface>

      <Text style={styles.section}>소리 골라서 연습</Text>
      <View style={styles.list}>
        <Card onPress={() => start('MIXED')} style={styles.setCard} accessibilityLabel="모든 소리 섞어서 시작">
          <View style={[styles.setBadge, styles.mixBadge]}>
            <Icon name="sparkle" size={22} color={colors.primaryText} />
          </View>
          <View style={styles.flex1}>
            <Text style={styles.setTitle}>모든 소리 섞기</Text>
            <Text style={styles.setSub}>6가지 소리에서 골고루</Text>
          </View>
          <Icon name="chevronRight" size={18} color={colors.borderDark} />
        </Card>

        {SOUND_ORDER.map((sound) => {
          const s = stats.get(sound);
          const [a, b] = MINIMAL_PAIRS[sound][0];
          const c = s ? scoreColors(s.accuracy) : null;
          return (
            <Card
              key={sound}
              onPress={() => start(sound)}
              style={[styles.setCard, highlight === sound && styles.highlight]}
              accessibilityLabel={`${SOUND_LABELS[sound]} 연습${s ? `, 정답률 ${s.accuracy}%` : ''}`}
            >
              <View style={[styles.setBadge, c ? { backgroundColor: c.bg, borderColor: c.fg } : null]}>
                <Text style={[styles.setBadgeText, c ? { color: c.text } : null]} numberOfLines={1} adjustsFontSizeToFit>
                  {SOUND_LABELS[sound]}
                </Text>
              </View>
              <View style={[styles.flex1, styles.setBody]}>
                <View style={styles.setRow}>
                  <Text style={styles.setPair}>
                    {a} / {b}
                  </Text>
                  {s ? <Text style={[styles.setScore, { color: c!.text }]}>{s.accuracy}%</Text> : null}
                </View>
                {s ? (
                  <>
                    <ProgressBar value={s.accuracy / 100} color={c!.fg} height={8} />
                    <Text style={styles.setSub}>{s.total}문제 풀었어요</Text>
                  </>
                ) : (
                  <Text style={styles.setSub}>아직 안 해봤어요</Text>
                )}
              </View>
              <Icon name="chevronRight" size={18} color={colors.borderDark} />
            </Card>
          );
        })}
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.backgroundTint },
  content: { padding: spacing.lg, paddingBottom: spacing.xxl },
  flex1: { flex: 1 },
  title: { fontSize: font.h2, fontWeight: weight.heavy, color: colors.text },
  sub: { marginTop: spacing.xs, fontSize: font.small, color: colors.textSub },
  intro: { padding: spacing.lg },
  modes: { flexDirection: 'row', gap: spacing.md, marginTop: spacing.lg },
  section: { marginTop: spacing.xl, marginBottom: spacing.md, fontSize: font.title, fontWeight: weight.heavy, color: colors.text },
  list: { gap: spacing.md },
  setCard: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingVertical: spacing.md },
  highlight: { borderColor: colors.accent, borderBottomColor: colors.accentDark },
  setBadge: {
    width: 56,
    height: 56,
    borderRadius: radius.chip,
    borderWidth: 2,
    borderColor: colors.accentEdgeSoft,
    backgroundColor: colors.accentSoft,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
  },
  mixBadge: { backgroundColor: colors.primarySoft, borderColor: colors.primaryEdgeOnWhite },
  setBadgeText: { fontSize: font.body, fontWeight: weight.heavy, color: colors.accentDark },
  setBody: { gap: spacing.xs },
  setRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline' },
  setTitle: { fontSize: font.body + 1, fontWeight: weight.heavy, color: colors.text },
  setPair: { fontSize: font.body + 1, fontFamily: enFont.heavy, color: colors.text },
  setScore: { fontSize: font.body, fontFamily: enFont.black },
  setSub: { fontSize: font.caption, color: colors.textSub },
});
