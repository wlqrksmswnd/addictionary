import { useEffect, useMemo, useRef, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { lookupWord } from '../api/dictionary';
import { addGameSession, type GameAnswer } from '../api/history';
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
import { colors, enFont, font, spacing, weight } from '../constants/theme';
import { buildQuestions } from '../data/minimalPairs';
import type { RootStackParamList } from '../navigation/types';
import { confirm } from '../utils/confirm';

type Props = NativeStackScreenProps<RootStackParamList, 'GameListen'>;

/** 2.6 발음 맞추기 — 듣고 고르기. 채점이 필요 없어서 AI 모델 없이 동작 */
export function GameListenScreen({ navigation, route }: Props) {
  const { sound } = route.params;
  const [round, setRound] = useState(0); // "다시 하기"마다 새 문제
  const questions = useMemo(() => buildQuestions(sound), [sound, round]);

  const [index, setIndex] = useState(0);
  const [picked, setPicked] = useState<0 | 1 | null>(null);
  const [checked, setChecked] = useState(false);
  const [answers, setAnswers] = useState<GameAnswer[]>([]);
  const [combo, setCombo] = useState(0);
  const [bestCombo, setBestCombo] = useState(0);
  const [audio, setAudio] = useState<Record<string, string | undefined>>({});
  const saved = useRef(false);

  const done = index >= questions.length;
  const q = questions[Math.min(index, questions.length - 1)];
  const answerWord = q.choices[q.answer];
  const isCorrect = picked === q.answer;

  // 원어민 음성 미리 찾아두기 (없으면 TTS)
  useEffect(() => {
    let alive = true;
    const words = [...new Set(questions.map((x) => x.choices[x.answer]))];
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
    const correct = answers.filter((a) => a.correct).length;
    const accuracy = answers.length ? Math.round((correct / answers.length) * 100) : 0;
    return (
      <LessonLayout
        progress={1}
        onClose={() => navigation.goBack()}
        footer={
          <View style={styles.row}>
            <Button3D style={styles.flex1} title="다시 하기" variant="secondary" size="lg" onPress={restart} />
            <Button3D style={styles.flex1} title="완료" size="lg" onPress={() => navigation.goBack()} />
          </View>
        }
      >
        <View style={styles.celebrate}>
          <CelebrationView
            title={accuracy >= 80 ? '귀가 트였어요!' : accuracy >= 50 ? '잘하고 있어요!' : '조금만 더 해봐요!'}
            subtitle={sound === 'MIXED' ? '모든 소리 섞기' : `${SOUND_LABELS[sound]} 듣기 연습`}
            stats={[
              { icon: 'target', label: '정답률', value: accuracy, unit: '%', color: colors.good, soft: colors.goodSoft },
              { icon: 'bolt', label: '최고 콤보', value: bestCombo, color: colors.yellowDark, soft: colors.yellowSoft },
              { icon: 'check', label: '맞힌 문제', value: correct, unit: `/${answers.length}`, color: colors.accent, soft: colors.accentSoft },
            ]}
          />
        </View>
      </LessonLayout>
    );
  }

  const wrongWord = picked !== null && picked !== q.answer ? q.choices[picked] : null;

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
        <View style={styles.listen}>
          {/* 문제마다 새로 만들어 이전 음성이 남지 않게 */}
          <ListenControls key={`${round}-${index}`} text={answerWord} audioUrl={audio[answerWord]} size={72} showSource />
        </View>
        <View style={styles.row}>
          {([0, 1] as const).map((i) => (
            <ChoiceButton
              key={q.choices[i]}
              style={styles.flex1}
              label={q.choices[i]}
              state={stateOf(i)}
              onPress={checked ? undefined : () => setPicked(i)}
            />
          ))}
        </View>
      </LessonLayout>

      <FeedbackSheet
        visible={checked}
        kind={isCorrect ? 'correct' : 'wrong'}
        title={isCorrect ? '정답이에요!' : '아쉬워요'}
        body={isCorrect ? undefined : `정답: ${answerWord}`}
        actionTitle={index + 1 >= questions.length ? '결과 보기' : '계속'}
        onContinue={next}
      >
        {checked ? (
          <View style={styles.feedback}>
            <View style={styles.compare}>
              <View style={styles.compareItem}>
                <Text style={styles.compareWord}>{answerWord}</Text>
                <PhonemeText word={answerWord} />
              </View>
              {wrongWord ? (
                <View style={styles.compareItem}>
                  <Text style={[styles.compareWord, styles.compareWrong]}>{wrongWord}</Text>
                  <PhonemeText word={wrongWord} />
                </View>
              ) : null}
            </View>
            {!isCorrect ? <TipCard sound={q.sound} variant="compact" /> : null}
          </View>
        ) : null}
      </FeedbackSheet>
    </View>
  );
}

const styles = StyleSheet.create({
  flex1: { flex: 1 },
  row: { flexDirection: 'row', gap: spacing.md },
  tag: { fontSize: font.small, fontWeight: weight.heavy, color: colors.accentDark },
  prompt: { marginTop: spacing.xs, fontSize: font.h2, fontWeight: weight.heavy, color: colors.text },
  listen: { alignItems: 'center', marginVertical: spacing.xxl },
  celebrate: { flex: 1, justifyContent: 'center' },
  feedback: { gap: spacing.md },
  compare: { flexDirection: 'row', gap: spacing.lg },
  compareItem: { gap: 2 },
  compareWord: { fontSize: font.title + 2, fontFamily: enFont.black, color: colors.goodText },
  compareWrong: { color: colors.poorText, textDecorationLine: 'line-through' },
});
