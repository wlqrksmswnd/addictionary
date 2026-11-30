import { useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { listCategories } from '../api/categories';
import { lookupWord } from '../api/dictionary';
import { addGameSession, type GameAnswer } from '../api/history';
import { getSettings } from '../api/settings';
import { Button3D } from '../components/ui/Button3D';
import { CelebrationView } from '../components/ui/CelebrationView';
import { ChoiceButton, type ChoiceState } from '../components/ui/ChoiceButton';
import { FeedbackSheet } from '../components/ui/FeedbackSheet';
import { Icon } from '../components/ui/Icon';
import { LessonLayout } from '../components/ui/LessonLayout';
import { ListenControls } from '../components/ui/ListenControls';
import { PhonemeText } from '../components/ui/PhonemeText';
import { StatPill } from '../components/ui/StatPill';
import { TipCard } from '../components/ui/TipCard';
import { SOUND_LABELS } from '../constants/sounds';
import { cardBorder, colors, enFont, font, radius, scoreColors, spacing, weight } from '../constants/theme';
import { buildQuestions } from '../data/minimalPairs';
import type { RootStackParamList } from '../navigation/types';
import type { SoundPairId } from '../types/api';
import { confirm } from '../utils/confirm';

type Props = NativeStackScreenProps<RootStackParamList, 'GameListen'>;

/** 원어민 음성을 찾다가 이 시간이 지나면 기다리지 않고 TTS로 시작 */
const AUDIO_WAIT_MS = 4000;

/** 2.6 발음 맞추기 — 듣고 고르기. 채점이 필요 없어서 AI 모델 없이 동작 */
export function GameListenScreen({ navigation, route }: Props) {
  const { sound } = route.params;
  const [round, setRound] = useState(0); // "다시 하기"마다 새 문제
  const questions = useMemo(() => buildQuestions(sound), [sound, round]);
  // AI 음성 말하기 속도: 설정의 느리게 속도에서 시작, 속도 버튼으로 한 단계씩 (문제가 바뀌어도 유지)
  const [speed, setSpeed] = useState(() => getSettings().slowRate);

  const [index, setIndex] = useState(0);
  const [picked, setPicked] = useState<0 | 1 | null>(null);
  const [checked, setChecked] = useState(false);
  const [answers, setAnswers] = useState<GameAnswer[]>([]);
  const [combo, setCombo] = useState(0);
  const [bestCombo, setBestCombo] = useState(0);
  const [audio, setAudio] = useState<Record<string, string | undefined>>({});
  const [audioReady, setAudioReady] = useState(false);
  const saved = useRef(false);

  const done = index >= questions.length;
  const q = questions[Math.min(index, questions.length - 1)];
  const answerWord = q.choices[q.answer];
  const otherWord = q.choices[q.answer === 0 ? 1 : 0];
  const isCorrect = picked === q.answer;

  // 원어민 음성 미리 찾아두기 (없으면 TTS). 출처 라벨이 중간에 바뀌지 않게 다 찾은 뒤 문제를 보여줌
  useEffect(() => {
    let alive = true;
    setAudioReady(false);
    const words = [...new Set(questions.flatMap((x) => x.choices))];
    const timer = setTimeout(() => alive && setAudioReady(true), AUDIO_WAIT_MS);
    Promise.allSettled(words.map((w) => lookupWord(w))).then((results) => {
      if (!alive) return;
      const map: Record<string, string | undefined> = {};
      results.forEach((r, i) => (map[words[i]] = r.status === 'fulfilled' ? r.value.audioUrl : undefined));
      setAudio(map);
      setAudioReady(true);
    });
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [questions]);

  // 다 풀면 기록 저장 (한 번만)
  useEffect(() => {
    if (!done || saved.current) return;
    saved.current = true;
    addGameSession({
      mode: 'listen',
      sound,
      total: answers.length,
      correct: answers.filter((a) => a.correct).length,
      bestCombo,
      answers,
    });
  }, [done, answers, bestCombo, sound]);

  const check = () => {
    if (picked === null || checked) return;
    const correct = picked === q.answer;
    setChecked(true); // 진동은 FeedbackSheet가 나타날 때 한 번
    setAnswers((a) => [...a, { sound: q.sound, word: answerWord, correct }]);
    if (correct) {
      const next = combo + 1;
      setCombo(next);
      setBestCombo((b) => Math.max(b, next));
    } else setCombo(0);
  };

  const next = () => {
    if (!checked) return; // 연속 탭으로 두 문제 넘어가는 것 방지
    setChecked(false);
    setPicked(null);
    setIndex((i) => i + 1);
  };

  const restart = () => {
    saved.current = false;
    setAnswers([]);
    setCombo(0);
    setBestCombo(0);
    setPicked(null);
    setChecked(false);
    setIndex(0);
    setRound((r) => r + 1);
  };

  const close = async () => {
    if (done || index === 0) return navigation.goBack();
    const ok = await confirm({ title: '그만할까요?', message: '이번 판 기록은 저장되지 않아요.', confirmText: '그만하기' });
    if (ok) navigation.goBack();
  };

  const stateOf = (i: 0 | 1): ChoiceState => {
    if (!checked) return picked === i ? 'selected' : 'idle';
    if (i === q.answer) return 'correct';
    return picked === i ? 'wrong' : 'dimmed';
  };

  if (done) {
    return (
      <GameResult
        sound={sound}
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
        footer={<Button3D title="확인" size="lg" disabled={picked === null || checked} onPress={check} />}
      >
        <Text style={styles.tag}>
          {SOUND_LABELS[q.sound]} · {index + 1}/{questions.length}
        </Text>
        <Text style={styles.prompt}>들리는 단어를 고르세요</Text>

        {/* 듣기 버튼은 가운데, 보기는 엄지가 닿는 아래쪽 */}
        <View style={styles.listen}>
          {audioReady ? (
            <>
              {/* 문제마다 새로 만들어 이전 음성이 남지 않게 + 처음 한 번 자동 재생 */}
              <ListenControls
                key={`${round}-${index}`}
                text={answerWord}
                audioUrl={audio[answerWord]}
                size={72}
                showSource
                autoPlay
                rate={speed}
                onRateChange={setSpeed}
              />
              <Text style={styles.listenHint}>다시 들으려면 스피커를 누르세요</Text>
            </>
          ) : (
            <View style={styles.loading}>
              <ActivityIndicator color={colors.primary} />
              <Text style={styles.listenHint}>원어민 음성을 찾고 있어요</Text>
            </View>
          )}
        </View>

        <View style={styles.row}>
          {([0, 1] as const).map((i) => (
            <ChoiceButton
              key={q.choices[i]}
              style={styles.flex1}
              label={q.choices[i]}
              state={stateOf(i)}
              onPress={checked || !audioReady ? undefined : () => setPicked(i)}
            />
          ))}
        </View>
      </LessonLayout>

      <FeedbackSheet
        visible={checked}
        kind={isCorrect ? 'correct' : 'wrong'}
        title={isCorrect ? '정답이에요!' : '아쉬워요'}
        actionTitle={index + 1 >= questions.length ? '결과 보기' : '계속'}
        onContinue={next}
      >
        {checked ? (
          <View style={styles.feedback}>
            {/* 두 단어를 나란히 — 이번 문제의 소리만 강조해서 차이가 보이게 */}
            <View style={styles.compare}>
              <View style={styles.compareItem}>
                <Text style={styles.compareLabel}>정답</Text>
                <Text style={styles.compareWord}>{answerWord}</Text>
                <PhonemeText word={answerWord} only={q.sound} />
              </View>
              <View style={styles.compareItem}>
                <Text style={styles.compareLabel}>{isCorrect ? '헷갈리는 짝' : '고른 단어'}</Text>
                <Text style={[styles.compareWord, isCorrect ? styles.compareOther : styles.compareWrong]}>{otherWord}</Text>
                <PhonemeText word={otherWord} only={q.sound} />
              </View>
            </View>
            {!isCorrect ? <TipCard sound={q.sound} variant="compact" /> : null}
          </View>
        ) : null}
      </FeedbackSheet>
    </View>
  );
}

export type Question = ReturnType<typeof buildQuestions>[number];

/** 한 판 결과: 정답률·콤보 + 틀린 단어 다시 듣기 + 다음 할 일(이 소리 문장 연습) */
export function GameResult({
  sound,
  mode = 'listen',
  questions,
  answers,
  bestCombo,
  audio,
  onRestart,
  onClose,
  onPractice,
}: {
  sound: SoundPairId | 'MIXED';
  /** 결과 문구용 */
  mode?: 'listen' | 'speak';
  questions: Question[];
  answers: GameAnswer[];
  bestCombo: number;
  audio: Record<string, string | undefined>;
  onRestart: () => void;
  onClose: () => void;
  onPractice: (categoryId: string) => void;
}) {
  const correct = answers.filter((a) => a.correct).length;
  const accuracy = answers.length ? Math.round((correct / answers.length) * 100) : 0;
  const c = scoreColors(accuracy);
  const missed = questions.filter((_, i) => answers[i] && !answers[i].correct);

  // 다음에 연습할 소리: 한 소리 판이면 그 소리, 섞기 판이면 가장 많이 틀린 소리
  const focus: SoundPairId | null = useMemo(() => {
    if (sound !== 'MIXED') return sound;
    const counts = new Map<SoundPairId, number>();
    for (const m of missed) counts.set(m.sound, (counts.get(m.sound) ?? 0) + 1);
    return [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? null;
  }, [sound, missed]);

  const [categoryId, setCategoryId] = useState<string | null>(null);
  useEffect(() => {
    if (!focus) return;
    listCategories().then((cs) => setCategoryId(cs.find((x) => x.sound === focus)?.id ?? null));
  }, [focus]);

  return (
    <LessonLayout
      progress={1}
      onClose={onClose}
      footer={
        <View style={styles.row}>
          <Button3D style={styles.flex1} title="다시 하기" variant="secondary" size="lg" onPress={onRestart} />
          {focus && categoryId ? (
            <Button3D style={styles.flex1} title={`${SOUND_LABELS[focus]} 문장 연습`} size="lg" onPress={() => onPractice(categoryId)} />
          ) : (
            <Button3D style={styles.flex1} title="완료" size="lg" onPress={onClose} />
          )}
        </View>
      }
    >
      <CelebrationView
        title={accuracy >= 80 ? (mode === 'speak' ? '발음이 또렷해요!' : '귀가 트였어요!') : accuracy >= 50 ? '잘하고 있어요!' : '조금만 더 해봐요!'}
        subtitle={`${sound === 'MIXED' ? '모든 소리 섞기' : `${SOUND_LABELS[sound]} ${mode === 'speak' ? '말하기' : '듣기'} 연습`} · ${answers.length}문제 중 ${correct}개 맞혔어요`}
        stats={[
          { icon: 'target', label: '정답률', value: accuracy, unit: '%', color: c.fg, soft: c.bg },
          { icon: 'bolt', label: '최고 콤보', value: bestCombo, color: colors.yellowDark, soft: colors.yellowSoft },
        ]}
      />

      {missed.length > 0 ? (
        <View style={styles.missed}>
          <Text style={styles.missedTitle}>{mode === 'speak' ? '다르게 들린 단어 다시 듣기' : '틀린 단어 다시 듣기'}</Text>
          {missed.map((m, i) => {
            const right = m.choices[m.answer];
            const wrong = m.choices[m.answer === 0 ? 1 : 0];
            return (
              <View key={`${right}-${i}`} style={styles.missedRow}>
                <View style={styles.flex1}>
                  <Text style={styles.missedPair}>
                    <Text style={styles.missedRight}>{right}</Text>
                    <Text style={styles.missedVs}>  vs  </Text>
                    {wrong}
                  </Text>
                  <PhonemeText word={right} only={m.sound} />
                </View>
                <ListenControls text={right} audioUrl={audio[right]} size={44} showSlow={false} />
              </View>
            );
          })}
        </View>
      ) : null}
    </LessonLayout>
  );
}

const styles = StyleSheet.create({
  flex1: { flex: 1 },
  row: { flexDirection: 'row', gap: spacing.md },
  tag: { fontSize: font.small, fontWeight: weight.heavy, color: colors.accentDark },
  prompt: { marginTop: spacing.xs, fontSize: font.h2, fontWeight: weight.heavy, color: colors.text },
  listen: { flex: 1, minHeight: 200, alignItems: 'center', justifyContent: 'center', gap: spacing.md, paddingVertical: spacing.xl },
  listenHint: { fontSize: font.small, fontWeight: weight.bold, color: colors.textSub },
  loading: { alignItems: 'center', gap: spacing.sm },
  feedback: { gap: spacing.md },
  compare: { flexDirection: 'row', gap: spacing.xl },
  compareItem: { gap: 2 },
  compareLabel: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.textSub },
  compareWord: { fontSize: font.title + 2, fontFamily: enFont.black, color: colors.goodText },
  compareWrong: { color: colors.poorText, textDecorationLine: 'line-through' },
  compareOther: { color: colors.text },

  missed: { marginTop: spacing.xl, gap: spacing.sm },
  missedTitle: { fontSize: font.title, fontWeight: weight.heavy, color: colors.text, marginBottom: spacing.xs },
  missedRow: {
    ...cardBorder,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderRadius: radius.card,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
    backgroundColor: colors.surface,
  },
  missedPair: { fontSize: font.body + 1, fontFamily: enFont.heavy, color: colors.textSub },
  missedRight: { color: colors.text },
  missedVs: { fontSize: font.small, fontFamily: enFont.bold, color: colors.textSub },
});
