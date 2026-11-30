import { useEffect, useMemo, useRef, useState } from 'react';
import { Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { retryMessage } from '../api/assess';
import { lookupWord } from '../api/dictionary';
import { judgeSpoken } from '../api/game';
import { addGameSession, type GameAnswer } from '../api/history';
import { getSettings } from '../api/settings';
import { EmptyState } from '../components/ui/EmptyState';
import { FeedbackSheet } from '../components/ui/FeedbackSheet';
import { Icon } from '../components/ui/Icon';
import { LessonLayout } from '../components/ui/LessonLayout';
import { ListenControls } from '../components/ui/ListenControls';
import { PhonemeText } from '../components/ui/PhonemeText';
import { RecordButton, type RecordState } from '../components/ui/RecordButton';
import { StatPill } from '../components/ui/StatPill';
import { TipCard } from '../components/ui/TipCard';
import { SOUND_LABELS } from '../constants/sounds';
import { colors, enFont, font, radius, spacing, weight } from '../constants/theme';
import { buildQuestions } from '../data/minimalPairs';
import { useRecorder } from '../hooks/useRecorder';
import type { RootStackParamList } from '../navigation/types';
import { confirm } from '../utils/confirm';
import { GameResult } from './GameListenScreen';

type Props = NativeStackScreenProps<RootStackParamList, 'GameSpeak'>;

/** 단어 하나라 짧게 */
const MAX_MS = 3000;

type Verdict = { kind: 'correct' | 'wrong'; heardWord: string };

/**
 * 2.6 발음 맞추기 — 말하고 맞히기. 화면의 단어를 말하면 서버(POST /game/speak)가
 * 그 단어와 헷갈리는 짝 중 어느 쪽으로 들렸는지 판정한다. 판단이 어려우면 다시 말하게 한다(오답 처리 안 함).
 */
export function GameSpeakScreen({ navigation, route }: Props) {
  const { sound } = route.params;
  const [round, setRound] = useState(0);
  const questions = useMemo(() => buildQuestions(sound), [sound, round]);
  // AI 음성 말하기 속도: 설정의 느리게 속도에서 시작, 속도 버튼으로 한 단계씩 (문제가 바뀌어도 유지)
  const [speed, setSpeed] = useState(() => getSettings().slowRate);

  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<GameAnswer[]>([]);
  const [combo, setCombo] = useState(0);
  const [bestCombo, setBestCombo] = useState(0);
  const [judging, setJudging] = useState(false);
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [audio, setAudio] = useState<Record<string, string | undefined>>({});
  const saved = useRef(false);

  const done = index >= questions.length;
  const q = questions[Math.min(index, questions.length - 1)];
  const target = q.choices[q.answer];
  const alternative = q.choices[q.answer === 0 ? 1 : 0];

  // 원어민 음성은 있으면 쓰고, 기다리지 않음 (말하기가 중심)
  useEffect(() => {
    let alive = true;
    const words = [...new Set(questions.flatMap((x) => x.choices))];
    Promise.allSettled(words.map((w) => lookupWord(w))).then((results) => {
      if (!alive) return;
      const map: Record<string, string | undefined> = {};
      results.forEach((r, i) => (map[words[i]] = r.status === 'fulfilled' ? r.value.audioUrl : undefined));
      setAudio(map);
    });
    return () => {
      alive = false;
    };
  }, [questions]);

  useEffect(() => {
    if (!done || saved.current) return;
    saved.current = true;
    addGameSession({
      mode: 'speak',
      sound,
      total: answers.length,
      correct: answers.filter((a) => a.correct).length,
      bestCombo,
      answers,
    });
  }, [done, answers, bestCombo, sound]);

  const judge = async (rec: { uri: string | null; durationMs: number }) => {
    recorder.reset();
    if (!rec.uri) {
      console.warn('[game-speak] 녹음 파일 주소가 없음', rec);
      setNotice('녹음 파일을 만들지 못했어요. 다시 눌러서 말해 주세요.');
      return;
    }
    if (rec.durationMs < 300) {
      console.warn('[game-speak] 녹음이 너무 짧음', rec);
      setNotice('조금 더 길게, 또박또박 말해 주세요.');
      return;
    }
    setNotice(null);
    setJudging(true);
    try {
      const r = await judgeSpoken(rec.uri, target, alternative);
      if (r.status === 'retry') {
        setNotice(retryMessage(r.retryReason));
      } else if (r.heard === 'unclear' || r.heard === null) {
        setNotice(`${target}인지 ${alternative}인지 헷갈려요. 한 번 더 또렷하게 말해 볼까요?`);
      } else {
        const correct = r.heard === 'target';
        setAnswers((a) => [...a, { sound: q.sound, word: target, correct }]);
        if (correct) {
          const next = combo + 1;
          setCombo(next);
          setBestCombo((b) => Math.max(b, next));
        } else setCombo(0);
        setVerdict({ kind: correct ? 'correct' : 'wrong', heardWord: correct ? target : alternative });
      }
    } catch (e) {
      setNotice(e instanceof Error ? e.message : '판정하지 못했어요. 다시 말해 주세요.');
    } finally {
      setJudging(false);
    }
  };

  const recorder = useRecorder({ maxMs: MAX_MS, onAutoStop: judge });

  const onRecordPress = async () => {
    if (judging || verdict) return;
    if (recorder.phase === 'recording') judge(await recorder.stop());
    else {
      setNotice(null);
      await recorder.start();
    }
  };

  const next = () => {
    if (!verdict) return;
    setVerdict(null);
    setNotice(null);
    setIndex((i) => i + 1);
  };

  const restart = () => {
    saved.current = false;
    setAnswers([]);
    setCombo(0);
    setBestCombo(0);
    setVerdict(null);
    setNotice(null);
    setIndex(0);
    setRound((r) => r + 1);
  };

  const close = async () => {
    if (done || answers.length === 0) return navigation.goBack();
    const ok = await confirm({ title: '그만할까요?', message: '이번 판 기록은 저장되지 않아요.', confirmText: '그만하기' });
    if (ok) navigation.goBack();
  };

  if (recorder.permission === 'denied') {
    return (
      <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
        <EmptyState
          icon="mic"
          tone="poor"
          title="마이크 권한이 필요해요"
          body={'말하기 게임은 마이크를 써야 해요.\n설정에서 마이크를 허용해 주세요.'}
          action={{ title: '설정 열기', onPress: () => Linking.openSettings() }}
        />
      </ScrollView>
    );
  }

  if (done) {
    return (
      <GameResult
        sound={sound}
        mode="speak"
        questions={questions}
        answers={answers}
        bestCombo={bestCombo}
        audio={audio}
        onRestart={restart}
        onClose={() => navigation.goBack()}
        onPractice={(categoryId) => navigation.replace('Category', { categoryId })}
      />
    );
  }

  const recState: RecordState = judging ? 'analyzing' : recorder.phase === 'recording' ? 'recording' : 'idle';

  return (
    <View style={styles.flex1}>
      <LessonLayout
        progress={index / questions.length}
        onClose={close}
        right={
          combo >= 2 ? (
            <StatPill
              icon={<Icon name="bolt" size={20} color={colors.yellow} />}
              value={`${combo}`}
              color={colors.yellowDark}
              accessibilityLabel={`${combo}연속 정답`}
            />
          ) : null
        }
      >
        <Text style={styles.tag}>
          {SOUND_LABELS[q.sound]} · {index + 1}/{questions.length}
        </Text>
        <Text style={styles.prompt}>이 단어를 말해 보세요</Text>

        <View style={styles.wordBox}>
          <Text style={styles.word}>{target}</Text>
          <PhonemeText word={target} only={q.sound} />
          <Text style={styles.vs}>
            헷갈리는 짝 <Text style={styles.vsWord}>{alternative}</Text>
          </Text>
          <ListenControls
            key={`${round}-${index}`}
            text={target}
            audioUrl={audio[target]}
            size={48}
            showSource
            rate={speed}
            onRateChange={setSpeed}
          />
        </View>

        <View style={styles.record}>
          <RecordButton
            state={recState}
            onPress={onRecordPress}
            level={recorder.phase === 'recording' ? recorder.level : undefined}
            elapsedMs={recorder.elapsedMs}
            maxMs={MAX_MS}
          />
          {recorder.error ? <Text style={styles.notice}>{recorder.error}</Text> : null}
          <Text style={[styles.hint, notice && styles.notice]} accessibilityLiveRegion="polite">
            {judging ? '어떻게 들렸는지 듣고 있어요…' : notice ?? '버튼을 누르고 단어를 말한 뒤 다시 누르세요 (최대 3초)'}
          </Text>
        </View>
      </LessonLayout>

      <FeedbackSheet
        visible={!!verdict}
        kind={verdict?.kind ?? 'correct'}
        title={verdict?.kind === 'correct' ? `${target}으로 들렸어요!` : `${verdict?.heardWord ?? alternative}으로 들렸어요`}
        actionTitle={index + 1 >= questions.length ? '결과 보기' : '계속'}
        onContinue={next}
      >
        {verdict ? (
          <View style={styles.feedback}>
            <View style={styles.compare}>
              <View style={styles.compareItem}>
                <Text style={styles.compareLabel}>말할 단어</Text>
                <Text style={styles.compareWord}>{target}</Text>
                <PhonemeText word={target} only={q.sound} />
              </View>
              <View style={styles.compareItem}>
                <Text style={styles.compareLabel}>헷갈리는 짝</Text>
                <Text style={[styles.compareWord, styles.compareOther]}>{alternative}</Text>
                <PhonemeText word={alternative} only={q.sound} />
              </View>
            </View>
            {verdict.kind === 'wrong' ? <TipCard sound={q.sound} variant="compact" /> : null}
          </View>
        ) : null}
      </FeedbackSheet>
    </View>
  );
}

const styles = StyleSheet.create({
  flex1: { flex: 1 },
  screen: { flex: 1, backgroundColor: colors.background },
  content: { padding: spacing.lg },
  tag: { fontSize: font.small, fontWeight: weight.heavy, color: colors.accentDark },
  prompt: { marginTop: spacing.xs, fontSize: font.h2, fontWeight: weight.heavy, color: colors.text },
  wordBox: {
    marginTop: spacing.xl,
    alignItems: 'center',
    gap: spacing.sm,
    paddingVertical: spacing.xl,
    borderRadius: radius.card,
    backgroundColor: colors.accentSoft,
  },
  word: { fontSize: font.display, fontFamily: enFont.black, color: colors.text },
  vs: { fontSize: font.small, color: colors.textSub },
  vsWord: { fontFamily: enFont.heavy, color: colors.text },
  record: { flex: 1, minHeight: 220, alignItems: 'center', justifyContent: 'center', gap: spacing.lg },
  hint: { fontSize: font.small, fontWeight: weight.bold, color: colors.textSub, textAlign: 'center', paddingHorizontal: spacing.lg },
  notice: { color: colors.poorText },
  feedback: { gap: spacing.md },
  compare: { flexDirection: 'row', gap: spacing.xl },
  compareItem: { gap: 2 },
  compareLabel: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.textSub },
  compareWord: { fontSize: font.title + 2, fontFamily: enFont.black, color: colors.goodText },
  compareOther: { color: colors.text },
});
