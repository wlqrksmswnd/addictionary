import { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import type { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { getHomeSummary } from '../api/home';
import { onHistoryChange } from '../api/history';
import { pronounce, soundsIn } from '../api/pronunciation';
import { useSettings } from '../api/settings';
import { ScoreSparkline } from '../components/ScoreSparkline';
import { Button3D } from '../components/ui/Button3D';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/EmptyState';
import { FadeIn } from '../components/ui/FadeIn';
import { GradientSurface } from '../components/ui/GradientSurface';
import { Icon } from '../components/ui/Icon';
import { LogoMark } from '../components/ui/LogoMark';
import { ListenControls } from '../components/ui/ListenControls';
import { ProgressBar } from '../components/ui/ProgressBar';
import { StatPill } from '../components/ui/StatPill';
import { SOUND_LABELS } from '../constants/sounds';
import { colors, enFont, font, radius, scoreColors, spacing, weight } from '../constants/theme';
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
      console.warn('홈 요약 계산 실패', e);
      setState({ status: 'error', message: '학습 기록을 읽지 못했어요. 잠시 후 다시 시도해 주세요.' });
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

  const { dailyGoal } = useSettings();
  // 오늘 목표 문장 수는 설정값 사용 (서버 연동 후에도 기기 설정)
  const data = state.status === 'ready' ? { ...state.data, dailyGoal: { ...state.data.dailyGoal, target: dailyGoal } } : null;

  return (
    <View style={styles.screen}>
      {/* 상단 상태줄 */}
      <View style={[styles.topBar, { paddingTop: insets.top + spacing.sm }]}>
        <LogoMark size={36} />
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

        {data && <HomeContent data={data} onPractice={goPractice} onGame={goGame} />}
      </ScrollView>
    </View>
  );
}

type ContentProps = {
  data: HomeSummary;
  onPractice: (text: string, sentenceId: string, categoryId?: string) => void;
  onGame: (pair?: SoundPairId) => void;
};

function HomeContent({ data, onPractice, onGame }: ContentProps) {
  const { recommended, weakSounds, testedSounds, recentScores, dailyGoal } = data;
  const goalLeft = Math.max(dailyGoal.target - dailyGoal.done, 0);
  // 게임 기록이 하나도 없으면 빈 카드 두 개 대신 시작 안내 하나만
  const firstRun = testedSounds === 0 && recentScores.length === 0;

  return (
    <>
      <Text style={styles.greeting}>
        {goalLeft > 0 ? `오늘 목표까지 ${goalLeft}회 남았어요` : '오늘 목표 달성! 한 번 더 해볼까요?'}
      </Text>
      <ProgressBar
        style={styles.goalBar}
        value={dailyGoal.target ? dailyGoal.done / dailyGoal.target : 0}
        color={colors.yellow}
        height={10}
      />

      {/* 오늘의 추천 문장 — 히어로 카드 */}
      {recommended && (
        <FadeIn index={0}>
        <GradientSurface>
          <View style={styles.heroTag}>
            <Icon name="sparkle" size={14} color={colors.yellow} />
            <Text style={styles.heroTagText}>오늘의 추천 · {recommended.reason}</Text>
          </View>
          <FocusSentence text={recommended.text} sound={recommended.focusSound} />
          <View style={styles.heroListen}>
            <ListenControls text={recommended.text} onColor size={48} />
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

      {firstRun ? (
        <FadeIn index={1}>
          <StartGuide onGame={() => onGame()} />
        </FadeIn>
      ) : (
        <>
          {/* 내 취약 소리 — 세트 카드 목록 */}
          <FadeIn index={1}>
          <SectionTitle title="내가 약한 소리" hint={weakSounds.length > 0 ? '게임 정답률' : undefined} />
          {weakSounds.length > 0 ? (
            <View style={styles.list}>
              {weakSounds.map((s, i) => (
                <WeakSoundCard key={s.id} sound={s} rank={i + 1} onPress={() => onGame(s.id)} />
              ))}
            </View>
          ) : testedSounds > 0 ? (
            <Card tone="tint" style={styles.noWeak} onPress={() => onGame()} accessibilityLabel="약한 소리가 없어요. 다른 소리 게임 하러 가기">
              <View style={styles.noWeakIcon}>
                <Icon name="check" size={20} color={colors.textOnColor} />
              </View>
              <View style={styles.flex1}>
                <Text style={styles.noWeakTitle}>약한 소리가 없어요</Text>
                <Text style={styles.noWeakBody}>연습한 소리 모두 정답률 80% 이상이에요. 다른 소리도 해볼까요?</Text>
              </View>
              <Icon name="chevronRight" size={18} color={colors.accent} />
            </Card>
          ) : (
            <Card>
              <Text style={styles.cardNote}>게임을 조금 더 하면 약한 소리를 찾아드려요.</Text>
            </Card>
          )}
          </FadeIn>

          {/* 최근 듣기 정답률 (게임 기록) — 발음 점수는 AI 모델 연결 후 추가 */}
          {recentScores.length > 0 && (
            <FadeIn index={2}>
            <SectionTitle title="최근 듣기 정답률" />
            <Card>
              <RecentScoreHeader scores={recentScores.map((p) => p.score)} />
              {recentScores.length > 1 ? <ScoreSparkline points={recentScores} /> : null}
            </Card>
            </FadeIn>
          )}
        </>
      )}
    </>
  );
}

/** 추천 문장 — 목표 소리가 들어 있는 단어에 밑줄 (CMU 사전 기준) */
function FocusSentence({ text, sound }: { text: string; sound: SoundPairId }) {
  const parts = useMemo(
    () =>
      text.split(/(\s+)/).map((part) => {
        const m = part.match(/^([^A-Za-z']*)([A-Za-z']+)(.*)$/);
        if (!m) return { before: part, word: '', after: '', hit: false };
        const tokens = pronounce(m[2].toLowerCase());
        return { before: m[1], word: m[2], after: m[3], hit: !!tokens && soundsIn(tokens).includes(sound) };
      }),
    [text, sound],
  );
  const anyHit = parts.some((p) => p.hit);

  return (
    <>
      <Text style={styles.heroSentence}>
        {parts.map((p, i) => (
          <Text key={i}>
            {p.before}
            {p.hit ? <Text style={styles.heroHit}>{p.word}</Text> : p.word}
            {p.after}
          </Text>
        ))}
      </Text>
      {anyHit ? (
        <View style={styles.heroHint}>
          <Text style={styles.heroHintText}>밑줄 친 단어에 {SOUND_LABELS[sound]} 소리가 있어요</Text>
        </View>
      ) : null}
    </>
  );
}

/** 기록이 없을 때: 무엇부터 할지 순서로 안내 */
function StartGuide({ onGame }: { onGame: () => void }) {
  return (
    <>
      <SectionTitle title="이렇게 시작해 보세요" />
      <Card style={styles.guide}>
        <GuideStep n={1} title="추천 문장 듣고 따라 하기" body="위 카드에서 원어민 소리를 듣고 연습을 시작해요." />
        <GuideStep n={2} title="게임 한 판으로 약한 소리 찾기" body="ship / sheep처럼 헷갈리는 두 단어를 골라요. 끝나면 약한 소리와 정답률이 여기에 쌓여요." />
        <Button3D
          variant="accent"
          title="게임 한 판 하기"
          subtitle="10문제 · 약 1분"
          icon={<Icon name="headphones" size={22} color={colors.textOnColor} />}
          onPress={onGame}
          style={styles.guideAction}
        />
      </Card>
    </>
  );
}

function GuideStep({ n, title, body }: { n: number; title: string; body: string }) {
  return (
    <View style={styles.step}>
      <View style={styles.stepNum}>
        <Text style={styles.stepNumText}>{n}</Text>
      </View>
      <View style={styles.flex1}>
        <Text style={styles.stepTitle}>{title}</Text>
        <Text style={styles.stepBody}>{body}</Text>
      </View>
    </View>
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
  const down = diff !== null && diff < 0;
  const diffLabel =
    diff === null ? null : diff === 0 ? '지난번과 같아요' : `지난번보다 ${Math.abs(diff)}% ${diff > 0 ? '올랐어요' : '내려갔어요'}`;
  return (
    // 숫자는 기본 글자색 — 막 오르는 중인 70%가 주황(경고)처럼 보이지 않게. 변화는 옆 알약이 알려줌
    <View style={styles.scoreHeader} accessible accessibilityLabel={`가장 최근 듣기 정답률 ${latest}%${diffLabel ? `, ${diffLabel}` : ''}`}>
      <Text style={styles.scoreBig}>{latest}</Text>
      <Text style={styles.scoreUnit}>%</Text>
      {diffLabel && (
        <View style={[styles.diffPill, { backgroundColor: down ? colors.poorSoft : colors.goodSoft }]}>
          <Text style={[styles.diffText, { color: down ? colors.poorText : colors.goodText }]}>{diffLabel}</Text>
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
  stats: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  gear: { marginLeft: spacing.xs, padding: spacing.xs },
  content: { paddingHorizontal: spacing.lg, paddingTop: spacing.lg, paddingBottom: spacing.xxl },
  greeting: { fontSize: font.title, fontWeight: weight.heavy, color: colors.text, marginBottom: spacing.sm },
  goalBar: { marginBottom: spacing.lg },
  center: { alignItems: 'center', justifyContent: 'center', paddingVertical: spacing.xl, gap: spacing.sm },
  muted: { fontSize: font.body, color: colors.textSub, textAlign: 'center' },
  cardNote: { fontSize: font.body, lineHeight: 22, fontWeight: weight.bold, color: colors.textSub },
  flex1: { flex: 1 },

  guide: { gap: spacing.lg },
  step: { flexDirection: 'row', gap: spacing.md },
  stepNum: {
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepNumText: { fontSize: font.body, fontFamily: enFont.black, color: colors.primaryText },
  stepTitle: { fontSize: font.body + 1, fontWeight: weight.heavy, color: colors.text, marginTop: 3 },
  stepBody: { marginTop: 2, fontSize: font.small, lineHeight: 19, fontWeight: weight.bold, color: colors.textSub },
  guideAction: { marginTop: spacing.xs },

  noWeak: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  noWeakIcon: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: colors.good,
    alignItems: 'center',
    justifyContent: 'center',
  },
  noWeakTitle: { fontSize: font.body + 1, fontWeight: weight.heavy, color: colors.text },
  noWeakBody: { marginTop: 2, fontSize: font.small, lineHeight: 19, fontWeight: weight.bold, color: colors.textSub },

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
  heroHit: { fontFamily: enFont.black, textDecorationLine: 'underline' },
  // 장식 원 위에 놓일 수 있는 작은 흰 글자 → onColorDim 칸 (DESIGN.md)
  heroHint: {
    alignSelf: 'flex-start',
    marginTop: -spacing.xs,
    marginBottom: spacing.md,
    backgroundColor: colors.onColorDim,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: 3,
  },
  heroHintText: { fontSize: font.small, fontWeight: weight.bold, color: colors.textOnColor },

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
  scoreBig: { fontSize: font.display, fontFamily: enFont.black, color: colors.text },
  scoreUnit: { fontSize: font.body, color: colors.textSub, fontWeight: weight.bold },
  diffPill: { marginLeft: 'auto', alignSelf: 'center', borderRadius: radius.pill, paddingHorizontal: spacing.md, paddingVertical: spacing.xs },
  diffText: { fontSize: font.small, fontWeight: weight.heavy },
});
