import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { retryMessage } from '../api/assess';
import { getCategory, nextItem } from '../api/categories';
import { listHistory, practicedItemIds } from '../api/history';
import { ResultView } from '../components/ResultView';
import { Button3D } from '../components/ui/Button3D';
import { EmptyState } from '../components/ui/EmptyState';
import { colors, spacing } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';
import type { CategoryItem } from '../types/api';

type Props = NativeStackScreenProps<RootStackParamList, 'Result'>;

/** 2.3 발음 검사 결과 (+ 2.4 음소 상세 시트). 본문은 ResultView (기록 상세와 같이 씀) */
export function ResultScreen({ navigation, route }: Props) {
  const { text, audioUri, result, categoryId, sentenceId } = route.params;
  const insets = useSafeAreaInsets();
  const [next, setNext] = useState<CategoryItem | null>(null);

  // 카테고리에서 연습했으면 다음에 연습할 항목 (방금 연습한 것은 기록에 이미 저장됨)
  useEffect(() => {
    if (!categoryId) return;
    let alive = true;
    Promise.all([getCategory(categoryId), listHistory()]).then(([category, entries]) => {
      if (alive && category) setNext(nextItem(category, practicedItemIds(entries), sentenceId));
    });
    return () => {
      alive = false;
    };
  }, [categoryId, sentenceId]);

  // 같은 발음 검사 화면을 다음 문장으로 바꿔서 돌아감 (화면이 쌓이지 않게)
  const goNext = (item: CategoryItem) => navigation.popTo('Practice', { text: item.text, sentenceId: item.id, categoryId });

  if (result.status === 'retry') {
    return (
      <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
        <EmptyState
          icon="mic"
          tone="poor"
          title="다시 또박또박 읽어주세요"
          body={`${retryMessage(result.retryReason)}\n조용한 곳에서 문장 전체를 읽어주세요.`}
          action={{ title: '다시 녹음', onPress: () => navigation.goBack() }}
        />
      </ScrollView>
    );
  }

  return (
    <View style={styles.screen}>
      <ResultView text={text} audioUri={audioUri} result={result} />
      <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.lg }]}>
        <Button3D style={styles.flex1} variant={next ? 'secondary' : 'primary'} title="다시 녹음" onPress={() => navigation.goBack()} />
        {next ? <Button3D style={styles.flex1} title="다음 문장" onPress={() => goNext(next)} /> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  content: { padding: spacing.lg, paddingBottom: spacing.xxl },
  flex1: { flex: 1 },
  footer: {
    flexDirection: 'row',
    gap: spacing.md,
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.md,
    borderTopWidth: 2,
    borderTopColor: colors.border,
    backgroundColor: colors.background,
  },
});
