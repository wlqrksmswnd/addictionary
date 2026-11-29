import { useEffect, useState } from 'react';
import { Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { assessPronunciation } from '../api/assess';
import { hasBackend } from '../api/client';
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
 * 2.2 발음 검사 — 녹음 → 서버 채점(POST /evaluate, src/api/assess.ts) → 결과.
 * 채점 결과 전체와 녹음은 기기 기록에 남겨 기록 탭에서 다시 볼 수 있다.
 */
export function PracticeScreen({ navigation, route }: Props) {
  const text = route.params?.text;
  const sentenceId = route.params?.sentenceId;
  const categoryId = route.params?.categoryId;
  const [analyzing, setAnalyzing] = useState(false);
  const [step, setStep] = useState(0);
  const [last, setLast] = useState<{ uri: string | null; durationMs: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const analyze = async (rec: { uri: string | null; durationMs: number }) => {
    if (!text) return;
    setLast(rec);
    setError(null);
    setAnalyzing(true);
    setStep(0);
    let result;
    try {
      result = await assessPronunciation({ text, audioUri: rec.uri, durationMs: rec.durationMs });
    } catch (e) {
      console.warn('[practice] 채점 실패', e);
      setError(e instanceof Error ? e.message : '채점하지 못했어요. 잠시 후 다시 시도해 주세요.');
      setAnalyzing(false);
      recorder.reset();
      return;
    }
    if (result.status === 'ok') {
      await addPracticeAttempt({
        text,
        itemId: sentenceId,
        categoryId,
        score: result.score,
        isMock: result.isMock,
        result,
        audioUri: rec.uri,
      });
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

  // 분석 단계 표시 (서버 응답을 기다리는 동안 1.2초마다 다음 단계, 마지막 단계에서 멈춤)
  useEffect(() => {
    if (!analyzing) return;
    const id = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 1200);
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
      {!hasBackend() ? (
        <View style={styles.mockBadge}>
          <Icon name="sparkle" size={14} color={colors.fairText} />
          <Text style={styles.mockText}>서버 주소가 없어 채점할 수 없어요 · 설정 → 서버 주소</Text>
        </View>
      ) : null}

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
        {error && !analyzing ? (
          <View style={styles.errorBox}>
            <Text style={styles.error}>{error}</Text>
            {last ? (
              <Pressable accessibilityRole="button" onPress={() => analyze(last)} style={({ pressed }) => [styles.retryBtn, pressed && { opacity: 0.7 }]}>
                <Text style={styles.retryText}>같은 녹음으로 다시 채점</Text>
              </Pressable>
            ) : null}
          </View>
        ) : null}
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
  errorBox: { alignItems: 'center', gap: spacing.sm, paddingHorizontal: spacing.lg },
  retryBtn: { minHeight: 44, justifyContent: 'center', paddingHorizontal: spacing.lg, borderRadius: radius.pill, backgroundColor: colors.poorSoft },
  retryText: { fontSize: font.small, fontWeight: weight.heavy, color: colors.poorText },
});
