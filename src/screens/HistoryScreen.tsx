import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import type { NativeStackNavigationProp } from '@react-navigation/native-stack';
import {
  dailyAccuracy,
  dayKey,
  listHistory,
  onHistoryChange,
  soundStats,
  streakDays,
  WEAK_THRESHOLD,
  type HistoryEntry,
  type SoundStat,
} from '../api/history';
import { ScoreSparkline } from '../components/ScoreSparkline';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/EmptyState';
import { GradientSurface } from '../components/ui/GradientSurface';
import { Icon, type IconName } from '../components/ui/Icon';
import { ProgressBar } from '../components/ui/ProgressBar';
import { SOUND_IPA, SOUND_LABELS } from '../constants/sounds';
import { colors, enFont, font, radius, scoreColors, spacing, weight } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';
import type { SoundPairId } from '../types/api';

/** 홈·학습 탭과 같은 기준: 이만큼 풀어야 정답률을 믿고 약한 소리로 판단 */
const MIN_QUESTIONS = 3;
/** 최근 활동에 보여줄 개수 */
const ACTIVITY_LIMIT = 15;

type LoadState = { status: 'loading' } | { status: 'error' } | { status: 'ready'; entries: HistoryEntry[] };

/** 2.7 학습 기록 — 기기에 쌓인 게임·발음 검사 기록 */
export function HistoryScreen() {
  const navigation = useNavigation<NativeStackNavigationProp<RootStackParamList>>();
  const [state, setState] = useState<LoadState>({ status: 'loading' });

  const load = useCallback(async () => {
    try {
      setState({ status: 'ready', entries: await listHistory() });
    } catch (e) {
      console.warn('학습 기록 불러오기 실패', e);
      setState({ status: 'error' });
    }
  }, []);
  useEffect(() => {
    load();
    return onHistoryChange(load);
  }, [load]);

  if (state.status === 'loading') {
    return (
      <View style={[styles.screen, styles.center]}>
        <ActivityIndicator color={colors.primary} size="large" />
      </View>
    );
  }

  if (state.status === 'error') {
    return (
      <View style={[styles.screen, styles.center, styles.pad]}>
        <EmptyState
          icon="close"
          tone="poor"
          title="불러오지 못했어요"
          body="학습 기록을 읽지 못했어요. 잠시 후 다시 시도해 주세요."
          action={{
            title: '다시 시도',
            variant: 'secondary',
            onPress: () => {
              setState({ status: 'loading' });
              load();
            },
          }}
        />
      </View>
    );
  }

  const { entries } = state;

  if (entries.length === 0) {
    return (
      <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
        <EmptyState
          icon="chart"
          title="아직 기록이 없어요"
          body={'발음 맞추기 게임을 한 판 하면\n소리별 정답률과 약한 소리가 여기에 쌓여요.'}
          action={{ title: '게임 하러 가기', variant: 'accent', onPress: () => navigation.popTo('MainTabs', { screen: 'Game' }) }}
        />
      </ScrollView>
    );
  }

  const games = entries.filter((e) => e.kind === 'game');
  const totalQ = games.reduce((n, g) => n + g.total, 0);
  const totalCorrect = games.reduce((n, g) => n + g.correct, 0);
  const accuracy = totalQ ? Math.round((totalCorrect / totalQ) * 100) : null;
  const days = new Set(entries.map((e) => dayKey(e.at))).size;
  const points = dailyAccuracy(entries, 14);

  // 믿을 만한 소리(3문제 이상)는 정답률 낮은 순, 나머지는 아래로
  const all = soundStats(entries);
  const reliable = all.filter((s) => s.total >= MIN_QUESTIONS).sort((a, b) => a.accuracy - b.accuracy);
  const few = all.filter((s) => s.total < MIN_QUESTIONS);
  const weakest = reliable.find((s) => s.accuracy < WEAK_THRESHOLD)?.sound;

  const practice = (sound: SoundPairId) => navigation.navigate('GameListen', { sound });

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <GradientSurface style={styles.summary}>
        <Summary icon="flame" iconColor={colors.yellow} label="연속" value={`${streakDays(entries)}일`} />
        <Summary icon="clock" iconColor={colors.lilac} label="연습한 날" value={`${days}일`} />
        <Summary icon="target" iconColor={colors.textOnColor} label="듣기 정답률" value={accuracy === null ? '-' : `${accuracy}%`} />
      </GradientSurface>

      <Text style={styles.section}>소리별 정답률</Text>
      <Text style={styles.sectionSub}>눌러서 그 소리 게임 한 판</Text>
      <Card style={styles.soundList}>
        {all.length === 0 ? (
          <Text style={styles.muted}>아직 푼 문제가 없어요.</Text>
        ) : (
          [...reliable, ...few].map((s, i) => (
            <SoundRow
              key={s.sound}
              stat={s}
              first={i === 0}
              reliable={s.total >= MIN_QUESTIONS}
              weakest={s.sound === weakest}
              onPress={() => practice(s.sound)}
            />
          ))
        )}
      </Card>

      <Text style={styles.section}>날짜별 듣기 정답률</Text>
      <Card>
        {points.length > 1 ? (
          <ScoreSparkline points={points} />
        ) : (
          <Text style={styles.muted}>게임을 이틀 이상 하면 날짜별 정답률이 그려져요.</Text>
        )}
      </Card>

      <Text style={styles.section}>최근 활동</Text>
      <ActivityList entries={entries.slice(0, ACTIVITY_LIMIT)} />
      {entries.length > ACTIVITY_LIMIT ? <Text style={styles.note}>최근 {ACTIVITY_LIMIT}개만 보여줘요</Text> : null}
      {entries.some((e) => e.kind === 'practice') ? (
        <Text style={styles.note}>발음 검사를 누르면 그때 결과와 내 녹음을 다시 볼 수 있어요.</Text>
      ) : null}
    </ScrollView>
  );
}

function SoundRow({
  stat,
  first,
  reliable,
  weakest,
  onPress,
}: {
  stat: SoundStat;
  first: boolean;
  reliable: boolean;
  weakest: boolean;
  onPress: () => void;
}) {
  const c = scoreColors(stat.accuracy);
  const weak = reliable && stat.accuracy < WEAK_THRESHOLD;
  const label = SOUND_LABELS[stat.sound];
  const status = reliable ? `정답률 ${stat.accuracy}%, ${stat.total}문제${weak ? ', 약한 소리' : ''}` : `기록 부족, ${stat.total}문제`;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${label}, ${status}. 눌러서 ${label} 게임 하기`}
      onPress={onPress}
      style={({ pressed }) => [styles.soundRow, !first && styles.divider, pressed && styles.pressed]}
    >
      <View style={styles.soundHead}>
        <Text style={styles.soundLabel}>{label}</Text>
        <Text style={styles.soundIpa}>{SOUND_IPA[stat.sound]}</Text>
        {weakest ? (
          <View style={styles.practiceChip}>
            <Text style={styles.practiceChipText}>연습하기</Text>
          </View>
        ) : weak ? (
          <Text style={styles.weakTag}>약한 소리</Text>
        ) : null}
        <View style={styles.flex1} />
        <Text style={[styles.soundValue, { color: reliable ? c.text : colors.textSub }]}>{stat.accuracy}%</Text>
        <Icon name="chevronRight" size={16} color={colors.borderDark} />
      </View>
      <View style={styles.soundBarRow}>
        <View style={styles.flex1}>
          <ProgressBar value={stat.accuracy / 100} color={reliable ? c.fg : colors.disabledDark} height={8} />
        </View>
        <Text style={styles.soundCount}>{reliable ? `${stat.total}문제` : `기록 부족 · ${stat.total}문제`}</Text>
      </View>
    </Pressable>
  );
}

/** 날짜별로 묶은 최근 활동 */
function ActivityList({ entries }: { entries: HistoryEntry[] }) {
  const groups: { key: string; items: HistoryEntry[] }[] = [];
  for (const e of entries) {
    const key = dayKey(e.at);
    const g = groups[groups.length - 1];
    if (g && g.key === key) g.items.push(e);
    else groups.push({ key, items: [e] });
  }
  return (
    <View style={styles.activity}>
      {groups.map((g) => (
        <View key={g.key}>
          <Text style={styles.dayLabel}>{dayLabel(g.items[0].at)}</Text>
          <Card style={styles.dayCard}>
            {g.items.map((e, i) => (
              <ActivityRow key={e.id} entry={e} first={i === 0} />
            ))}
          </Card>
        </View>
      ))}
    </View>
  );
}

function ActivityRow({ entry: e, first }: { entry: HistoryEntry; first: boolean }) {
  const navigation = useNavigation();
  const game = e.kind === 'game';
  const pct = game ? Math.round((e.correct / e.total) * 100) : null;
  const practiceScore = !game && e.result && e.score !== null ? e.score : null;
  // 발음 검사 → 기록 상세(결과 저장된 기록만), 게임 → 같은 게임 다시
  const open = game
    ? () => navigation.navigate(e.mode === 'speak' ? 'GameSpeak' : 'GameListen', { sound: e.sound })
    : e.result
      ? () => navigation.navigate('SessionDetail', { attemptId: e.id })
      : undefined;
  return (
    <Pressable
      accessibilityRole={open ? 'button' : undefined}
      disabled={!open}
      onPress={open}
      style={({ pressed }) => [styles.activityRow, !first && styles.divider, pressed && { opacity: 0.6 }]}
    >
      <View style={[styles.activityIcon, { backgroundColor: game ? colors.accentSoft : colors.primarySoft }]}>
        <Icon name={game ? 'headphones' : 'mic'} size={18} color={game ? colors.accentDark : colors.primaryText} />
      </View>
      <View style={styles.flex1}>
        {game ? (
          <Text style={styles.activityTitle} numberOfLines={1}>
            {e.sound === 'MIXED' ? '섞어서' : SOUND_LABELS[e.sound]} {e.mode === 'speak' ? '말하기' : '듣기'}
          </Text>
        ) : (
          <Text style={styles.activitySentence} numberOfLines={1}>
            {e.text}
          </Text>
        )}
        <Text style={styles.activitySub}>
          {timeOf(e.at)} · {game ? `${e.correct}/${e.total} 정답` : e.isMock ? '발음 검사 (예시 결과)' : '발음 검사'}
        </Text>
      </View>
      {pct !== null ? <Text style={[styles.activityScore, { color: scoreColors(pct).text }]}>{pct}%</Text> : null}
      {practiceScore !== null ? (
        <Text style={[styles.activityScore, { color: scoreColors(practiceScore).text }]}>{practiceScore}점</Text>
      ) : null}
      {open ? <Icon name="chevronRight" size={16} color={colors.borderDark} /> : null}
    </Pressable>
  );
}

/** 그라데이션 위 요약 숫자 (흰 글자, 어두운 칸) */
function Summary({ icon, iconColor, label, value }: { icon: IconName; iconColor: string; label: string; value: string }) {
  return (
    <View style={styles.summaryItem} accessible accessibilityLabel={`${label} ${value}`}>
      <Icon name={icon} size={20} color={iconColor} />
      <Text style={styles.summaryValue}>{value}</Text>
      <Text style={styles.summaryLabel}>{label}</Text>
    </View>
  );
}

function dayLabel(iso: string) {
  const k = dayKey(iso);
  if (k === dayKey(new Date())) return '오늘';
  if (k === dayKey(new Date(Date.now() - 86_400_000))) return '어제';
  const d = new Date(iso);
  return `${d.getMonth() + 1}월 ${d.getDate()}일`;
}

function timeOf(iso: string) {
  const d = new Date(iso);
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.backgroundTint },
  content: { padding: spacing.lg, paddingBottom: spacing.xxl },
  center: { alignItems: 'center', justifyContent: 'center' },
  pad: { padding: spacing.xl },
  flex1: { flex: 1 },
  pressed: { opacity: 0.6 },
  divider: { borderTopWidth: 1, borderTopColor: colors.border },
  muted: { fontSize: font.body, color: colors.textSub, textAlign: 'center', paddingVertical: spacing.md },

  summary: { flexDirection: 'row', gap: spacing.sm, padding: spacing.md },
  summaryItem: { flex: 1, alignItems: 'center', gap: 2, paddingVertical: spacing.md, borderRadius: radius.card, backgroundColor: colors.onColorDim },
  summaryValue: { fontSize: font.h2, fontFamily: enFont.black, color: colors.textOnColor },
  summaryLabel: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.textOnColor },

  section: { marginTop: spacing.xl, fontSize: font.title, fontWeight: weight.heavy, color: colors.text },
  sectionSub: { marginTop: 2, fontSize: font.small, color: colors.textSub },

  soundList: { marginTop: spacing.md, paddingVertical: spacing.xs },
  soundRow: { paddingVertical: spacing.md, gap: spacing.sm },
  soundHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  soundLabel: { fontSize: font.body, fontWeight: weight.heavy, color: colors.text },
  soundIpa: { fontSize: font.small, fontWeight: weight.heavy, color: colors.accentDark },
  weakTag: {
    fontSize: font.caption,
    fontWeight: weight.heavy,
    color: colors.accentDark,
    backgroundColor: colors.accentSoft,
    paddingHorizontal: spacing.sm,
    paddingVertical: 1,
    borderRadius: radius.pill,
    overflow: 'hidden',
  },
  practiceChip: { backgroundColor: colors.accentDark, borderRadius: radius.pill, paddingHorizontal: spacing.sm, paddingVertical: 2 },
  practiceChipText: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.textOnColor },
  soundValue: { fontSize: font.body, fontFamily: enFont.black },
  soundBarRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  soundCount: { fontSize: font.caption, color: colors.textSub },

  activity: { marginTop: spacing.sm, gap: spacing.md },
  dayLabel: { fontSize: font.small, fontWeight: weight.heavy, color: colors.textSub, marginBottom: spacing.xs, marginLeft: spacing.xs },
  dayCard: { paddingVertical: spacing.xs },
  activityRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingVertical: spacing.sm },
  activityIcon: { width: 34, height: 34, borderRadius: 17, alignItems: 'center', justifyContent: 'center' },
  activityTitle: { fontSize: font.body, fontWeight: weight.heavy, color: colors.text },
  activitySentence: { fontSize: font.body, fontFamily: enFont.bold, color: colors.text },
  activitySub: { marginTop: 2, fontSize: font.caption, color: colors.textSub },
  activityScore: { fontSize: font.title, fontFamily: enFont.black },
  note: { marginTop: spacing.lg, fontSize: font.caption, color: colors.textSub, textAlign: 'center' },
});
