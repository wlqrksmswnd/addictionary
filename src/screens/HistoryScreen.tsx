import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import type { NativeStackNavigationProp } from '@react-navigation/native-stack';
import {
  dailyAccuracy,
  dayKey,
  listHistory,
  onHistoryChange,
  soundStats,
  streakDays,
  type HistoryEntry,
} from '../api/history';
import { ScoreSparkline } from '../components/ScoreSparkline';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/EmptyState';
import { GradientSurface } from '../components/ui/GradientSurface';
import { Icon, type IconName } from '../components/ui/Icon';
import { ProgressBar } from '../components/ui/ProgressBar';
import { SOUND_LABELS } from '../constants/sounds';
import { colors, enFont, font, radius, scoreColors, spacing, weight } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';

/** 2.7 학습 기록 — 기기에 쌓인 게임·발음 검사 기록 */
export function HistoryScreen() {
  const navigation = useNavigation<NativeStackNavigationProp<RootStackParamList>>();
  const [entries, setEntries] = useState<HistoryEntry[] | null>(null);

  const load = useCallback(async () => setEntries(await listHistory()), []);
  useEffect(() => {
    load();
    return onHistoryChange(load);
  }, [load]);

  if (!entries) {
    return (
      <View style={[styles.screen, styles.center]}>
        <ActivityIndicator color={colors.primary} size="large" />
      </View>
    );
  }

  if (entries.length === 0) {
    return (
      <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
        <EmptyState
          icon="chart"
          tone="yellow"
          title="아직 기록이 없어요"
          body={'게임을 하거나 발음 검사를 하면\n정답률과 약한 소리가 여기에 쌓여요.'}
          action={{ title: '게임 하러 가기', variant: 'accent', onPress: () => navigation.popTo('MainTabs', { screen: 'Game' }) }}
        />
      </ScrollView>
    );
  }

  const games = entries.filter((e) => e.kind === 'game');
  const practices = entries.filter((e) => e.kind === 'practice');
  const totalQ = games.reduce((n, g) => n + g.total, 0);
  const totalCorrect = games.reduce((n, g) => n + g.correct, 0);
  const accuracy = totalQ ? Math.round((totalCorrect / totalQ) * 100) : null;
  const days = new Set(entries.map((e) => dayKey(e.at))).size;
  const stats = soundStats(entries).sort((a, b) => a.accuracy - b.accuracy);
  const points = dailyAccuracy(entries, 14);

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <GradientSurface style={styles.summary}>
        <Summary icon="flame" iconColor={colors.yellow} label="연속" value={`${streakDays(entries)}일`} />
        <Summary icon="clock" iconColor={colors.lilac} label="연습한 날" value={`${days}일`} />
        <Summary icon="target" iconColor={colors.textOnColor} label="듣기 정답률" value={accuracy === null ? '-' : `${accuracy}%`} />
      </GradientSurface>

      <Text style={styles.section}>날짜별 듣기 정답률</Text>
      <Card>
        {points.length > 0 ? (
          <ScoreSparkline points={points} />
        ) : (
          <Text style={styles.muted}>게임을 하면 날짜별 정답률이 그려져요.</Text>
        )}
      </Card>

      <Text style={styles.section}>소리별 정답률</Text>
      <Card style={styles.soundList}>
        {stats.length === 0 ? (
          <Text style={styles.muted}>아직 푼 문제가 없어요.</Text>
        ) : (
          stats.map((s) => {
            const c = scoreColors(s.accuracy);
            return (
              <View key={s.sound} style={styles.soundRow}>
                <Text style={styles.soundLabel}>{SOUND_LABELS[s.sound]}</Text>
                <View style={styles.flex1}>
                  <ProgressBar value={s.accuracy / 100} color={c.fg} height={10} />
                </View>
                <Text style={[styles.soundValue, { color: c.text }]}>{s.accuracy}%</Text>
                <Text style={styles.soundCount}>{s.total}문제</Text>
              </View>
            );
          })
        )}
      </Card>

      <Text style={styles.section}>최근 활동</Text>
      <View style={styles.activity}>
        {entries.slice(0, 15).map((e) => (
          <Card key={e.id} style={styles.activityCard}>
            <View style={[styles.activityIcon, { backgroundColor: e.kind === 'game' ? colors.accentSoft : colors.primarySoft }]}>
              <Icon name={e.kind === 'game' ? 'headphones' : 'mic'} size={20} color={e.kind === 'game' ? colors.accentDark : colors.primaryText} />
            </View>
            <View style={styles.flex1}>
              <Text style={styles.activityTitle} numberOfLines={1}>
                {e.kind === 'game'
                  ? `듣고 고르기 · ${e.sound === 'MIXED' ? '섞어서' : SOUND_LABELS[e.sound]}`
                  : e.text}
              </Text>
              <Text style={styles.activitySub}>
                {formatWhen(e.at)}
                {e.kind === 'game' ? ` · ${e.correct}/${e.total} 정답` : e.isMock ? ' · 발음 검사 (예시 결과)' : ''}
              </Text>
            </View>
            {e.kind === 'game' ? (
              <Text style={[styles.activityScore, { color: scoreColors(Math.round((e.correct / e.total) * 100)).text }]}>
                {Math.round((e.correct / e.total) * 100)}%
              </Text>
            ) : null}
          </Card>
        ))}
      </View>
      {practices.length > 0 ? <Text style={styles.note}>발음 검사 점수는 AI 채점이 연결되면 기록에 반영돼요.</Text> : null}
    </ScrollView>
  );
}

/** 그라데이션 위 요약 숫자 (흰 글자, 반투명 흰 칸) */
function Summary({ icon, iconColor, label, value }: { icon: IconName; iconColor: string; label: string; value: string }) {
  return (
    <View style={styles.summaryItem}>
      <Icon name={icon} size={20} color={iconColor} />
      <Text style={styles.summaryValue}>{value}</Text>
      <Text style={styles.summaryLabel}>{label}</Text>
    </View>
  );
}

function formatWhen(iso: string) {
  const d = new Date(iso);
  const today = dayKey(new Date());
  const yesterday = dayKey(new Date(Date.now() - 86_400_000));
  const k = dayKey(d);
  const time = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  if (k === today) return `오늘 ${time}`;
  if (k === yesterday) return `어제 ${time}`;
  return `${d.getMonth() + 1}/${d.getDate()} ${time}`;
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.backgroundTint },
  content: { padding: spacing.lg, paddingBottom: spacing.xxl },
  center: { alignItems: 'center', justifyContent: 'center' },
  flex1: { flex: 1 },
  muted: { fontSize: font.body, color: colors.textSub, textAlign: 'center', paddingVertical: spacing.md },
  summary: { flexDirection: 'row', gap: spacing.sm, padding: spacing.md },
  summaryItem: { flex: 1, alignItems: 'center', gap: 2, paddingVertical: spacing.md, borderRadius: radius.card, backgroundColor: colors.onColorDim },
  summaryValue: { fontSize: font.h2, fontFamily: enFont.black, color: colors.textOnColor },
  summaryLabel: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.textOnColor },
  section: { marginTop: spacing.xl, marginBottom: spacing.md, fontSize: font.title, fontWeight: weight.heavy, color: colors.text },
  soundList: { gap: spacing.md },
  soundRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  soundLabel: { width: 64, fontSize: font.small, fontWeight: weight.heavy, color: colors.text },
  soundValue: { width: 44, textAlign: 'right', fontSize: font.body, fontFamily: enFont.black },
  soundCount: { width: 44, textAlign: 'right', fontSize: font.caption, color: colors.textSub },
  activity: { gap: spacing.sm },
  activityCard: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingVertical: spacing.md },
  activityIcon: { width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
  activityTitle: { fontSize: font.body, fontWeight: weight.heavy, color: colors.text },
  activitySub: { marginTop: 2, fontSize: font.caption, color: colors.textSub },
  activityScore: { fontSize: font.title, fontFamily: enFont.black },
  note: { marginTop: spacing.lg, fontSize: font.caption, color: colors.textSub, textAlign: 'center' },
});
