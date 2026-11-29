import { useEffect, useState } from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { getPracticeAttempt, type PracticeAttempt } from '../api/history';
import { recordingExists } from '../api/recordings';
import { ResultView } from '../components/ResultView';
import { Button3D } from '../components/ui/Button3D';
import { EmptyState } from '../components/ui/EmptyState';
import { colors, enFont, font, spacing, weight } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<RootStackParamList, 'SessionDetail'>;

/** 2.7 기록 상세 — 지난 발음 검사 결과를 결과 화면과 같은 모양(읽기 전용)으로. 녹음이 남아 있으면 구간 재생도 됨 */
export function SessionDetailScreen({ navigation, route }: Props) {
  const { attemptId } = route.params;
  const insets = useSafeAreaInsets();
  const [attempt, setAttempt] = useState<PracticeAttempt | null | undefined>(undefined);

  useEffect(() => {
    getPracticeAttempt(attemptId).then(setAttempt);
  }, [attemptId]);

  if (attempt === undefined) {
    return (
      <View style={[styles.screen, styles.center]}>
        <ActivityIndicator color={colors.primary} />
      </View>
    );
  }

  if (!attempt?.result) {
    return (
      <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
        <EmptyState icon="clock" title="결과를 찾을 수 없어요" body="기록이 지워졌거나 예전 버전에서 한 발음 검사예요." />
      </ScrollView>
    );
  }

  const audioUri = recordingExists(attempt.audioUri) ? attempt.audioUri! : null;
  const d = new Date(attempt.at);
  const when = `${d.getMonth() + 1}월 ${d.getDate()}일 ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;

  return (
    <View style={styles.screen}>
      <ResultView
        text={attempt.text}
        audioUri={audioUri}
        result={attempt.result}
        readOnly
        header={
          <View style={styles.header}>
            <Text style={styles.when}>{when}</Text>
            <Text style={styles.sentence}>{attempt.text}</Text>
          </View>
        }
      />
      <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.lg }]}>
        <Button3D
          title="이 문장 다시 연습"
          onPress={() =>
            navigation.navigate('Practice', { text: attempt.text, sentenceId: attempt.itemId, categoryId: attempt.categoryId })
          }
        />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  center: { alignItems: 'center', justifyContent: 'center' },
  content: { padding: spacing.lg },
  header: { gap: spacing.xs, marginBottom: spacing.md },
  when: { fontSize: font.caption, fontWeight: weight.bold, color: colors.textSub },
  sentence: { fontSize: font.title, fontFamily: enFont.heavy, color: colors.text },
  footer: {
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.md,
    borderTopWidth: 2,
    borderTopColor: colors.border,
    backgroundColor: colors.background,
  },
});
