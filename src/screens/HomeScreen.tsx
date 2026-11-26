import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import type { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { getHomeSummary } from '../api/home';
import { onHistoryChange } from '../api/history';
import { useSettings } from '../api/settings';
import { ScoreSparkline } from '../components/ScoreSparkline';
import { Button3D } from '../components/ui/Button3D';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/EmptyState';
import { FadeIn } from '../components/ui/FadeIn';
import { GradientSurface } from '../components/ui/GradientSurface';
import { Icon } from '../components/ui/Icon';
import { ListenControls } from '../components/ui/ListenControls';
import { ProgressBar } from '../components/ui/ProgressBar';
import { StatPill } from '../components/ui/StatPill';
import { colors, DEPTH, enFont, font, radius, scoreColors, spacing, weight } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';
import type { HomeSummary, SoundPairId, WeakSound } from '../types/api';

type LoadState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; data: HomeSummary };

export function HomeScreen() {
  const navigation = useNavigation<NativeStackNavigationProp<RootStackParamList>>();
  const insets = useSafeAreaInsets();
  const [state, setState] = useState<LoadState>({ status: 'loading' });
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await getHomeSummary();
      setState({ status: 'ready', data });
    } catch (e) {
      setState({ status: 'error', message: e instanceof Error ? e.message : '알 수 없는 오류가 발생했어요.' });
    }
  }, []);

  useEffect(() => {
    load();
    return onHistoryChange(load); // 게임·발음 검사 기록이 쌓이면 다시 계산
  }, [load]);

  const onRefresh = async () => {
    setRefreshing(true);
    await load();
    setRefreshing(false);
  };

  const retry = () => {
    setState({ status: 'loading' });
    load();
  };

  const goPractice = (text: string, sentenceId: string, categoryId?: string) =>
    navigation.navigate('Practice', { text, sentenceId, categoryId });
  // popTo: 이미 있는 탭 화면에서 탭만 바꿈 (React Navigation 7의 navigate는 같은 화면을 새로 쌓을 수 있음)
  const goGame = (pair?: SoundPairId) => navigation.popTo('MainTabs', { screen: 'Game', params: { pair } });
  const goLibrary = () => navigation.popTo('MainTabs', { screen: 'Library' });

  const { dailyGoal } = useSettings();
  // 오늘 목표 문장 수는 설정값 사용 (서버 연동 후에도 기기 설정)
  const data = state.status === 'ready' ? { ...state.data, dailyGoal: { ...state.data.dailyGoal, target: dailyGoal } } : null;

  return (
    <View style={styles.screen}>
      {/* 상단 상태줄 */}
      <View style={[styles.topBar, { paddingTop: insets.top + spacing.sm }]}>
        <Text style={styles.brand}>addictionary</Text>
        {data && (
          <View style={styles.stats}>
            <StatPill
              icon={<Icon name="flame" size={22} color={data.streakDays > 0 ? colors.yellow : colors.disabledDark} />}
              value={String(data.streakDays)}
              color={data.streakDays > 0 ? colors.yellowDark : colors.disabledText}
              accessibilityLabel={`${data.streakDays}일 연속 연습`}
            />
            <StatPill
              icon={<Icon name="target" size={22} color={colors.accent} />}
              value={`${data.dailyGoal.done}/${data.dailyGoal.target}`}
              color={colors.accentDark}
              accessibilityLabel={`오늘 목표 ${data.dailyGoal.target}회 중 ${data.dailyGoal.done}회 완료`}
            />
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="설정"
              hitSlop={8}
              onPress={() => navigation.navigate('Settings')}
              style={({ pressed }) => [styles.gear, pressed && { opacity: 0.6 }]}
            >
              <Icon name="gear" size={24} color={colors.textSub} />
            </Pressable>
          </View>
        )}
      </View>

      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
      >
        {state.status === 'loading' && (
          <View style={styles.center}>
            <ActivityIndicator color={colors.primary} size="large" />
            <Text style={styles.muted}>오늘의 연습을 준비하고 있어요…</Text>
          </View>
        )}

        {state.status === 'error' && (
          <EmptyState
            icon="close"
            tone="poor"
            title="불러오지 못했어요"
            body={state.message}
            action={{ title: '다시 시도', variant: 'secondary', onPress: retry }}
          />
        )}

        {data && <HomeContent data={data} onPractice={goPractice} onGame={goGame} onLibrary={goLibrary} />}
      </ScrollView>
    </View>
  );
}

type ContentProps = {
  data: HomeSummary;
  onPractice: (text: string, sentenceId: string, categoryId?: string) => void;
  onGame: (pair?: SoundPairId) => void;
  onLibrary: () => void;
};

function HomeContent({ data, onPractice, onGame, onLibrary }: ContentProps) {
  const { recommended, weakSounds, recentScores, dailyGoal } = data;
  const goalLeft = Math.max(dailyGoal.target - dailyGoal.done, 0);

  return (
    <>
      <Text style={styles.greeting}>
        {goalLeft > 0 ? `오늘 목표까지 연습 ${goalLeft}번 남았어요!` : '오늘 목표 달성! 한 번 더 해볼까요?'}
      </Text>
      <View style={styles.goalRow}>
        <ProgressBar style={styles.flex1} value={dailyGoal.target ? dailyGoal.done / dailyGoal.target : 0} color={colors.yellow} height={10} />
        <Text style={styles.goalText}>
          {Math.min(dailyGoal.done, dailyGoal.target)}/{dailyGoal.target}
        </Text>
      </View>

      {/* 오늘의 추천 문장 — 히어로 카드 */}
      {recommended && (
        <FadeIn index={0}>
        <GradientSurface>
          <View style={styles.heroTag}>
            <Icon name="sparkle" size={14} color={colors.yellow} />
            <Text style={styles.heroTagText}>오늘의 추천 · {recommended.reason}</Text>
          </View>
          <Text style={styles.heroSentence}>{recommended.text}</Text>
          <View style={styles.heroListen}>
            <ListenControls text={recommended.text} onColor size={40} />
          </View>
          <Button3D
            title="연습 시작"
            variant="white"
            size="lg"
            icon={<Icon name="mic" size={20} color={colors.primaryText} />}
            onPress={() => onPractice(recommended.text, recommended.id, recommended.categoryId)}
            accessibilityLabel={`추천 문장 연습 시작: ${recommended.text}`}
          />
        </GradientSurface>
        </FadeIn>
      )}

      {/* 내 취약 소리 — 세트 카드 목록 */}
      <FadeIn index={1}>
      <SectionTitle title="내가 약한 소리" hint={weakSounds.length > 0 ? '게임 정답률 · 눌러서 연습' : undefined} />
      {weakSounds.length === 0 ? (
        <Card>
          <Text style={styles.muted}>발음 맞추기 게임을 한 판 하면 약한 소리를 찾아드릴게요.</Text>
        </Card>
      ) : (
        <View style={styles.list}>
          {weakSounds.slice(0, 3).map((s, i) => (
            <WeakSoundCard key={s.id} sound={s} rank={i + 1} onPress={() => onGame(s.id)} />
          ))}
        </View>
      )}

      </FadeIn>

      {/* 최근 듣기 정답률 (게임 기록) — 발음 점수는 AI 모델 연결 후 추가 */}
      <FadeIn index={2}>
      <SectionTitle title="최근 듣기 정답률" />
      <Card>
        {recentScores.length === 0 ? (
          <EmptyState icon="chart" tone="yellow" title="아직 기록이 없어요" body="발음 맞추기 게임을 한 판 해보세요." style={styles.emptyInCard} />
        ) : (
          <>
            <RecentScoreHeader scores={recentScores.map((p) => p.score)} />
            <ScoreSparkline points={recentScores} />
          </>
        )}
      </Card>

      </FadeIn>

      {/* 빠른 시작 */}
      <FadeIn index={3}>
      <SectionTitle title="빠른 시작" />
      <View style={styles.quickRow}>
        <Button3D
          style={styles.flex1}
          size="lg"
          title="문장 연습"
          subtitle="카테고리·내 문장"
          icon={<Icon name="mic" size={22} color={colors.textOnColor} />}
          onPress={onLibrary}
        />
        <Button3D
          style={styles.flex1}
          size="lg"
          variant="accent"
          title="게임 하기"
          subtitle="ship / sheep"
          icon={<Icon name="headphones" size={22} color={colors.textOnColor} />}
          onPress={() => onGame(weakSounds[0]?.id)}
        />
      </View>
      </FadeIn>
    </>
  );
}

function SectionTitle({ title, hint }: { title: string; hint?: string }) {
  return (
    <View style={styles.sectionRow}>
      <Text style={styles.sectionTitle}>{title}</Text>
      {hint ? <Text style={styles.sectionHint}>{hint}</Text> : null}
    </View>
  );
}

function WeakSoundCard({ sound, rank, onPress }: { sound: WeakSound; rank: number; onPress: () => void }) {
  const c = scoreColors(sound.score);
  return (
    <Card onPress={onPress} style={styles.weakCard} accessibilityLabel={`약한 소리 ${rank}위 ${sound.label}, 정답률 ${sound.score}%, 게임으로 연습하기`}>
      <View style={[styles.weakBadge, { backgroundColor: c.bg, borderColor: c.fg }]}>
        <Text style={[styles.weakBadgeText, { color: c.text }]} numberOfLines={1} adjustsFontSizeToFit>
          {sound.label}
        </Text>
      </View>
      <View style={styles.weakBody}>
        <View style={styles.weakTitleRow}>
          <Text style={styles.weakExample} numberOfLines={1}>
            {sound.example}
          </Text>
          <Text style={[styles.weakScore, { color: c.text }]}>{sound.score}%</Text>
        </View>
        <ProgressBar value={sound.score / 100} color={c.fg} height={10} />
      </View>
      <Icon name="chevronRight" size={18} color={colors.borderDark} />
    </Card>
  );
}

function RecentScoreHeader({ scores }: { scores: number[] }) {
  const latest = scores[scores.length - 1];
  const prev = scores.length > 1 ? scores[scores.length - 2] : null;
  const diff = prev === null ? null : latest - prev;
  const up = diff !== null && diff >= 0;
  return (
    <View style={styles.scoreHeader}>
      <Text style={[styles.scoreBig, { color: scoreColors(latest).text }]}>{latest}</Text>
      <Text style={styles.scoreUnit}>%</Text>
      {diff !== null && (
        <View style={[styles.diffPill, { backgroundColor: up ? colors.goodSoft : colors.poorSoft }]}>
          <Text style={[styles.diffText, { color: up ? colors.goodText : colors.poorText }]}>
            {up ? '▲' : '▼'} {Math.abs(diff)}%p
          </Text>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.backgroundTint },
  topBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.sm,
    borderBottomWidth: 2,
    borderBottomColor: colors.border,
    backgroundColor: colors.background,
  },
  brand: { fontSize: font.h2, fontFamily: enFont.black, color: colors.primary, letterSpacing: -0.5 },
  stats: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  gear: { marginLeft: spacing.xs, padding: spacing.xs },
  content: { paddingHorizontal: spacing.lg, paddingTop: spacing.lg, paddingBottom: spacing.xxl },
  greeting: { fontSize: font.title, fontWeight: weight.heavy, color: colors.text, marginBottom: spacing.sm },
  goalRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, marginBottom: spacing.lg },
  goalText: { fontSize: font.small, fontWeight: weight.heavy, color: colors.text, minWidth: 32, textAlign: 'right' },
  center: { alignItems: 'center', justifyContent: 'center', paddingVertical: spacing.xl, gap: spacing.sm },
  muted: { fontSize: font.body, color: colors.textSub, textAlign: 'center' },
  emptyInCard: { paddingVertical: spacing.sm },
  flex1: { flex: 1 },

  heroTag: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    gap: spacing.xs,
    backgroundColor: colors.accentDeep,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 1,
  },
  heroTagText: { fontSize: font.small, fontWeight: weight.heavy, color: colors.textOnColor },
  heroSentence: {
    marginTop: spacing.lg,
    marginBottom: spacing.md,
    fontSize: font.h2 + 2,
    lineHeight: 32,
    fontFamily: enFont.heavy,
    color: colors.textOnColor,
  },

  heroListen: { marginBottom: spacing.lg },

  sectionRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', marginTop: spacing.xl + 4, marginBottom: spacing.md },
  sectionTitle: { fontSize: font.title + 2, fontWeight: weight.heavy, color: colors.text },
  sectionHint: { fontSize: font.caption, color: colors.textSub, fontWeight: weight.bold },

  list: { gap: spacing.md },
  weakCard: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingVertical: spacing.md },
  weakBadge: { width: 56, height: 56, borderRadius: radius.chip, borderWidth: 2, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 4 },
  weakBadgeText: { fontSize: font.title, fontFamily: enFont.black },
  weakBody: { flex: 1, gap: spacing.sm },
  weakTitleRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline', gap: spacing.sm },
  weakExample: { flex: 1, fontSize: font.body, fontFamily: enFont.bold, color: colors.text },
  weakScore: { fontSize: font.body, fontWeight: weight.heavy },

  scoreHeader: { flexDirection: 'row', alignItems: 'baseline', marginBottom: spacing.sm, gap: spacing.xs },
  scoreBig: { fontSize: font.display, fontFamily: enFont.black },
  scoreUnit: { fontSize: font.body, color: colors.textSub, fontWeight: weight.bold },
  diffPill: { marginLeft: 'auto', alignSelf: 'center', borderRadius: radius.pill, paddingHorizontal: spacing.md, paddingVertical: spacing.xs },
  diffText: { fontSize: font.small, fontWeight: weight.heavy },

  quickRow: { flexDirection: 'row', gap: spacing.md },
});
