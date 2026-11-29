import { useEffect, useState, type ReactNode } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import { fromEvaluateResponse, mockAssessment } from '../api/assess';
import { addPracticeAttempt } from '../api/history';
import { Button3D } from '../components/ui/Button3D';
import { CelebrationView } from '../components/ui/CelebrationView';
import { ChoiceButton, type ChoiceState } from '../components/ui/ChoiceButton';
import { EmptyState } from '../components/ui/EmptyState';
import { FeedbackSheet } from '../components/ui/FeedbackSheet';
import { FlipCard } from '../components/ui/FlipCard';
import { GradientSurface } from '../components/ui/GradientSurface';
import { Icon } from '../components/ui/Icon';
import { LessonLayout } from '../components/ui/LessonLayout';
import { ListenControls } from '../components/ui/ListenControls';
import { LoadingSteps } from '../components/ui/LoadingSteps';
import { ModeTile } from '../components/ui/ModeTile';
import { PhonemeText } from '../components/ui/PhonemeText';
import { RecordButton, type RecordState } from '../components/ui/RecordButton';
import { ScoreGauge } from '../components/ui/ScoreGauge';
import { StatPill } from '../components/ui/StatPill';
import { colors, enFont, font, radius, spacing, weight } from '../constants/theme';

/**
 * 개발용 공통 컴포넌트 미리보기 (설정 화면 맨 아래, __DEV__에서만 링크).
 * mock 값만 사용 — 실제 화면(2.2 발음 검사, 2.6 게임)을 만들 때 조립 예시로 참고.
 */
export function DesignPreviewScreen() {
  const navigation = useNavigation();
  const [recState, setRecState] = useState<RecordState>('idle');
  const [elapsed, setElapsed] = useState(0);
  const [step, setStep] = useState(0);
  const [gaugeKey, setGaugeKey] = useState(0);

  // 녹음 버튼 데모: idle → recording(타이머) → analyzing(단계 진행) → done
  useEffect(() => {
    if (recState === 'recording') {
      setElapsed(0);
      const id = setInterval(() => setElapsed((e) => e + 1000), 1000);
      return () => clearInterval(id);
    }
    if (recState === 'analyzing') {
      setStep(0);
      const id = setInterval(() => setStep((s) => s + 1), 900);
      return () => clearInterval(id);
    }
  }, [recState]);

  useEffect(() => {
    if (recState === 'analyzing' && step >= 3) setRecState('done');
  }, [recState, step]);

  const nextRec = () => setRecState((s) => (s === 'idle' ? 'recording' : s === 'recording' ? 'analyzing' : 'idle'));

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <Section title="서브 컬러 (보라 3단계) · GradientSurface">
        <View style={styles.swatches}>
          {[
            ['lilac', colors.lilac],
            ['violet', colors.violet],
            ['deepViolet', colors.deepViolet],
            ['primary', colors.primary],
            ['accentSoft', colors.accentSoft],
            ['tint', colors.backgroundTint],
          ].map(([name, c]) => (
            <View key={name} style={styles.swatch}>
              <View style={[styles.swatchColor, { backgroundColor: c }]} />
              <Text style={styles.swatchName}>{name}</Text>
            </View>
          ))}
        </View>
        <GradientSurface>
          <Text style={styles.gradientTitle}>hero — 흰 글자</Text>
        </GradientSurface>
        <GradientSurface variant="soft">
          <Text style={styles.gradientSoft}>soft — 진한 글자</Text>
        </GradientSurface>
      </Section>

      <Section title="레슨 화면 (LessonLayout + ChoiceButton + FeedbackSheet + CelebrationView)">
        <Button3D title="게임 흐름 데모 열기" variant="accent" icon={<Icon name="headphones" size={20} color={colors.textOnColor} />} onPress={() => navigation.navigate('LessonDemo')} />
      </Section>

      <Section title="발음 검사 결과 (예시 결과, 녹음 없이)">
        <View style={styles.row}>
          <Button3D
            style={styles.flex1}
            title="결과 화면"
            variant="secondary"
            onPress={async () => {
              const text = 'I think three of them are thirsty.';
              const result = await mockAssessment({ text, audioUri: null, durationMs: 3200 });
              // TH 카테고리 첫 문장으로 열어서 "다음 문장" 버튼까지 확인
              navigation.navigate('Result', { text, sentenceId: 'th-s1', categoryId: 'th', audioUri: null, result });
            }}
          />
          <Button3D
            style={styles.flex1}
            title="다시 녹음 안내"
            variant="secondary"
            onPress={async () => {
              const text = 'Very good.';
              const result = await mockAssessment({ text, audioUri: null, durationMs: 300 });
              navigation.navigate('Result', { text, audioUri: null, result });
            }}
          />
        </View>
      </Section>

      <Section title="서버 응답 변환 · 기록 상세 (개발용)">
        <View style={styles.row}>
          <Button3D
            style={styles.flex1}
            title="서버 예시 응답"
            variant="secondary"
            onPress={() => {
              // 백엔드 문서의 /evaluate 예시 응답을 앱 변환(fromEvaluateResponse)으로 그대로 그려 봄
              // eslint-disable-next-line @typescript-eslint/no-require-imports
              const raw = require('../../backend/docs/examples/evaluate_ok.json');
              const result = fromEvaluateResponse(raw);
              navigation.navigate('Result', { text: raw.sentence.text, audioUri: null, result });
            }}
          />
          <Button3D
            style={styles.flex1}
            title="기록 상세"
            variant="secondary"
            onPress={async () => {
              const text = 'I think three of them are thirsty.';
              const result = await mockAssessment({ text, audioUri: null, durationMs: 3200 });
              const attemptId = await addPracticeAttempt({ text, score: result.score, isMock: true, result, audioUri: null });
              navigation.navigate('SessionDetail', { attemptId });
            }}
          />
        </View>
      </Section>

      <Section title="ModeTile">
        <View style={styles.row}>
          <ModeTile style={styles.flex1} icon="headphones" tone="accent" title="듣고 고르기" subtitle="ship / sheep" badge="추천" onPress={() => {}} />
          <ModeTile style={styles.flex1} icon="mic" title="말하기" subtitle="AI가 들어봐요" locked />
        </View>
      </Section>

      <Section title="ScoreGauge">
        <View style={styles.gauges} key={gaugeKey}>
          <ScoreGauge score={92} size={100} caption="훌륭해요" />
          <ScoreGauge score={64} size={100} caption="좋아요" />
          <ScoreGauge score={38} size={100} caption="다시 해봐요" />
          <ScoreGauge score={null} size={100} />
        </View>
        <Button3D title="다시 재생" variant="secondary" onPress={() => setGaugeKey((k) => k + 1)} />
      </Section>

      <Section title="FlipCard (탭하면 뒤집기)">
        <FlipCard
          front={<Text style={styles.flipWord}>think</Text>}
          back={
            <View style={styles.flipBack}>
              <PhonemeText word="think" size="lg" showTags />
              <ListenControls text="think" />
            </View>
          }
        />
      </Section>

      <Section title="RecordButton + LoadingSteps (탭해서 상태 바꾸기)">
        <RecordButton state={recState} elapsedMs={elapsed} onPress={nextRec} />
        {recState === 'analyzing' || recState === 'done' ? (
          <LoadingSteps steps={['녹음 올리는 중', '소리 나누는 중', '채점하는 중']} current={recState === 'done' ? 3 : step} />
        ) : null}
      </Section>

      <Section title="EmptyState">
        <EmptyState icon="book" title="아직 추가한 문장이 없어요" body="연습하고 싶은 문장을 추가해 보세요." action={{ title: '추가하기', onPress: () => {} }} />
      </Section>
    </ScrollView>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <View style={styles.section}>
      <Text style={styles.sectionTitle}>{title}</Text>
      {children}
    </View>
  );
}

/** 게임 듣기 모드 흐름 데모: 문제 3개 → 완료 화면 */
const QUESTIONS = [
  { pair: ['ship', 'sheep'], answer: 1 },
  { pair: ['light', 'right'], answer: 0 },
  { pair: ['berry', 'very'], answer: 1 },
] as const;

export function LessonDemoScreen() {
  const navigation = useNavigation();
  const [index, setIndex] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [checked, setChecked] = useState(false);
  const [correctCount, setCorrectCount] = useState(0);
  const [combo, setCombo] = useState(0);
  const [bestCombo, setBestCombo] = useState(0);

  const done = index >= QUESTIONS.length;
  const q = QUESTIONS[Math.min(index, QUESTIONS.length - 1)];
  const isCorrect = picked === q.answer;

  const check = () => {
    setChecked(true);
    if (isCorrect) {
      setCorrectCount((c) => c + 1);
      setCombo((c) => {
        setBestCombo((b) => Math.max(b, c + 1));
        return c + 1;
      });
    } else setCombo(0);
  };

  const next = () => {
    setChecked(false);
    setPicked(null);
    setIndex((i) => i + 1);
  };

  const stateOf = (i: number): ChoiceState => {
    if (!checked) return picked === i ? 'selected' : 'idle';
    if (i === q.answer) return 'correct';
    return picked === i ? 'wrong' : 'dimmed';
  };

  if (done) {
    return (
      <LessonLayout
        progress={1}
        onClose={() => navigation.goBack()}
        footer={<Button3D title="완료" size="lg" onPress={() => navigation.goBack()} />}
      >
        <View style={styles.celebrate}>
          <CelebrationView
            title="연습 완료!"
            subtitle="귀가 점점 트이고 있어요"
            stats={[
              { icon: 'target', label: '정답률', value: Math.round((correctCount / QUESTIONS.length) * 100), unit: '%', color: colors.good, soft: colors.goodSoft },
              { icon: 'bolt', label: '최고 콤보', value: bestCombo, color: colors.yellowDark, soft: colors.yellowSoft },
              { icon: 'clock', label: '문제', value: QUESTIONS.length, unit: '개', color: colors.accent, soft: colors.accentSoft },
            ]}
          />
        </View>
      </LessonLayout>
    );
  }

  const answerWord = q.pair[q.answer];

  return (
    <View style={styles.flex1}>
      <LessonLayout
        progress={index / QUESTIONS.length}
        onClose={() => navigation.goBack()}
        right={
          combo >= 2 ? (
            <StatPill icon={<Icon name="bolt" size={20} color={colors.yellow} />} value={`${combo}`} color={colors.yellowDark} accessibilityLabel={`${combo}콤보`} />
          ) : null
        }
        footer={<Button3D title="확인" size="lg" disabled={picked === null} onPress={check} />}
      >
        <Text style={styles.prompt}>들리는 단어를 고르세요</Text>
        <View style={styles.listen}>
          <ListenControls text={answerWord} size={72} />
        </View>
        <View style={styles.row}>
          {q.pair.map((w, i) => (
            <ChoiceButton key={w} style={styles.flex1} label={w} state={stateOf(i)} onPress={() => setPicked(i)} />
          ))}
        </View>
      </LessonLayout>
      <FeedbackSheet
        visible={checked}
        kind={isCorrect ? 'correct' : 'wrong'}
        title={isCorrect ? '정답이에요!' : '아쉬워요'}
        body={isCorrect ? undefined : `정답: ${answerWord}`}
        onContinue={next}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  content: { padding: spacing.lg, paddingBottom: spacing.xxl, gap: spacing.xl },
  section: { gap: spacing.md },
  sectionTitle: { fontSize: font.small, fontWeight: weight.heavy, color: colors.textSub },
  row: { flexDirection: 'row', gap: spacing.md },
  flex1: { flex: 1 },
  gauges: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-around', rowGap: spacing.lg },
  flipWord: { fontSize: 44, fontFamily: enFont.black, color: colors.text },
  flipBack: { alignItems: 'center', gap: spacing.md },
  prompt: { fontSize: font.h2, fontWeight: weight.heavy, color: colors.text },
  listen: { alignItems: 'center', marginVertical: spacing.xxl },
  celebrate: { flex: 1, justifyContent: 'center' },
  swatches: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  swatch: { alignItems: 'center', gap: 2, width: 64 },
  swatchColor: { width: 48, height: 48, borderRadius: radius.chip, borderWidth: 2, borderColor: colors.border },
  swatchName: { fontSize: font.tiny, color: colors.textSub },
  gradientTitle: { fontSize: font.title, fontWeight: weight.heavy, color: colors.textOnColor },
  gradientSoft: { fontSize: font.title, fontWeight: weight.heavy, color: colors.text },
});
