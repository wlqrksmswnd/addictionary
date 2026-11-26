import { useEffect, useState } from 'react';
import { Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { assessPronunciation } from '../api/assess';
import { addPracticeAttempt } from '../api/history';
import { EmptyState } from '../components/ui/EmptyState';
import { FlipCard } from '../components/ui/FlipCard';
import { Icon } from '../components/ui/Icon';
import { ListenControls } from '../components/ui/ListenControls';
import { LoadingSteps } from '../components/ui/LoadingSteps';
import { MyVoiceButton } from '../components/ui/MyVoiceButton';
import { PhonemeText } from '../components/ui/PhonemeText';
import { RecordButton, type RecordState } from '../components/ui/RecordButton';
import { colors, enFont, font, radius, spacing, weight } from '../constants/theme';
import { useRecorder } from '../hooks/useRecorder';
import type { RootStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<RootStackParamList, 'Practice'>;

const MAX_MS = 15000;
const STEPS = ['녹음 올리는 중', '소리 나누는 중', '채점하는 중'];

/**
 * 2.2 발음 검사 — 녹음·다시 듣기는 실제로 동작, 채점은 예시 결과 (AI 모델 연결 전).
 */
export function PracticeScreen({ navigation, route }: Props) {
  const text = route.params?.text;
  const sentenceId = route.params?.sentenceId;
  const categoryId = route.params?.categoryId;
  const [analyzing, setAnalyzing] = useState(false);
  const [step, setStep] = useState(0);
  const [last, setLast] = useState<{ uri: string | null; durationMs: number } | null>(null);

  const analyze = async (rec: { uri: string | null; durationMs: number }) => {
    if (!text) return;
    setLast(rec);
    setAnalyzing(true);
    setStep(0);
    const result = await assessPronunciation({ text, audioUri: rec.uri, durationMs: rec.durationMs });
    if (result.status === 'ok') {
      await addPracticeAttempt({ text, itemId: sentenceId, categoryId, score: result.score, isMock: result.isMock });
    }
    setAnalyzing(false);
    recorder.reset();
    navigation.navigate('Result', { text, sentenceId, categoryId, audioUri: rec.uri, result });
  };

  const recorder = useRecorder({ maxMs: MAX_MS, onAutoStop: analyze });

  // 결과 화면의 "다음 문장"으로 문장이 바뀌면 이전 녹음은 비움
  useEffect(() => {
    setLast(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);

  // 분석 단계 표시 (예시 결과 동안 0.9초마다 다음 단계)
  useEffect(() => {
    if (!analyzing) return;
    const id = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 900);
    return () => clearInterval(id);
  }, [analyzing]);

  if (!text) {
    return (
      <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
        <EmptyState
          icon="book"
          title="연습할 문장을 골라주세요"
          body="학습 탭에서 카테고리나 내 문장을 골라 시작해요."
          action={{ title: '학습으로', onPress: () => navigation.popTo('MainTabs', { screen: 'Library' }) }}
        />
      </ScrollView>
    );
  }

  if (recorder.permission === 'denied') {
    return (
      <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
        <EmptyState
          icon="mic"
          tone="poor"
          title="마이크 권한이 필요해요"
          body={'발음을 들으려면 마이크를 써야 해요.\n설정에서 마이크를 허용해 주세요.'}
          action={{ title: '설정 열기', onPress: () => Linking.openSettings() }}
        />
      </ScrollView>
    );
  }

  const recState: RecordState = analyzing ? 'analyzing' : recorder.phase === 'recording' ? 'recording' : 'idle';

  const onRecordPress = async () => {
    if (analyzing) return;
    if (recorder.phase === 'recording') {
      const rec = await recorder.stop();
      analyze(rec);
    } else {
      await recorder.start();
    }
  };

  const words = text.split(/\s+/).map((w) => w.replace(/[^A-Za-z'-]/g, '')).filter(Boolean);

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <View style={styles.mockBadge}>
        <Icon name="sparkle" size={14} color={colors.fairText} />
        <Text style={styles.mockText}>AI 채점 준비 중 · 지금은 예시 결과를 보여줘요</Text>
      </View>

      <FlipCard
        key={text}
        minHeight={170}
        accessibilityLabel="문장 카드, 누르면 단어별 발음기호"
        front={
          <View style={styles.front}>
            <Text style={styles.sentence}>{text}</Text>
            <Text style={styles.flipHint}>눌러서 발음기호 보기</Text>
          </View>
        }
        back={
          <View style={styles.back}>
            {words.map((w, i) => (
              <View key={`${w}-${i}`} style={styles.backWord}>
                <Text style={styles.backWordText}>{w}</Text>
                <PhonemeText word={w} />
              </View>
            ))}
          </View>
        }
      />

      <View style={styles.listen}>
        <ListenControls key={text} text={text} showSource size={48} />
      </View>

      <View style={styles.record}>
        <RecordButton
          state={recState}
          onPress={onRecordPress}
          level={recorder.phase === 'recording' ? recorder.level : undefined}
          elapsedMs={recorder.elapsedMs}
          maxMs={MAX_MS}
        />
        {recorder.error ? <Text style={styles.error}>{recorder.error}</Text> : null}
        {analyzing ? (
          <View style={styles.steps}>
            <LoadingSteps steps={STEPS} current={step} />
          </View>
        ) : last?.uri ? (
          <MyVoiceButton uri={last.uri} label="방금 녹음 듣기" />
        ) : (
          <Text style={styles.hint}>원어민 발음을 듣고, 조용한 곳에서 또박또박 읽어보세요. (최대 15초)</Text>
        )}
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  content: { padding: spacing.lg, paddingBottom: spacing.xxl, gap: spacing.lg },
  mockBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    alignSelf: 'center',
    backgroundColor: colors.fairSoft,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
  },
  mockText: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.fairText },
  front: { alignItems: 'center', gap: spacing.md, padding: spacing.md },
  sentence: { fontSize: font.h2 + 2, lineHeight: 32, fontFamily: enFont.heavy, color: colors.text, textAlign: 'center' },
  flipHint: { fontSize: font.caption, fontWeight: weight.bold, color: colors.textSub },
  back: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: spacing.md, padding: spacing.md },
  backWord: { alignItems: 'center' },
  backWordText: { fontSize: font.body + 1, fontFamily: enFont.heavy, color: colors.text },
  listen: { alignItems: 'center' },
  record: { alignItems: 'center', gap: spacing.lg, marginTop: spacing.md },
  steps: { alignSelf: 'stretch', paddingHorizontal: spacing.xl },
  hint: { fontSize: font.small, color: colors.textSub, textAlign: 'center', paddingHorizontal: spacing.lg },
  error: { fontSize: font.small, fontWeight: weight.bold, color: colors.poorText, textAlign: 'center' },
});
