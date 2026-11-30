import { useCallback, useEffect, useLayoutEffect, useState } from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { getCategory, nextItem } from '../api/categories';
import { categoryProgress, listHistory, onHistoryChange, practicedItemIds } from '../api/history';
import { mainSoundsInText } from '../api/pronunciation';
import { Button3D } from '../components/ui/Button3D';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/EmptyState';
import { FadeIn } from '../components/ui/FadeIn';
import { GradientSurface } from '../components/ui/GradientSurface';
import { Icon } from '../components/ui/Icon';
import { ListenControls } from '../components/ui/ListenControls';
import { PhonemeText } from '../components/ui/PhonemeText';
import { ProgressBar } from '../components/ui/ProgressBar';
import { TipCard } from '../components/ui/TipCard';
import { SOUND_LABELS } from '../constants/sounds';
import { colors, DEPTH, enFont, font, radius, spacing, weight } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';
import type { Category, CategoryItem } from '../types/api';

type Props = NativeStackScreenProps<RootStackParamList, 'Category'>;

/** 학습 카테고리 상세 — 진행률, 이어서 연습, 항목 목록 */
export function CategoryScreen({ navigation, route }: Props) {
  const { categoryId } = route.params;
  const [category, setCategory] = useState<Category | null | undefined>(undefined);
  const [practiced, setPracticed] = useState<Set<string>>(new Set());

  const load = useCallback(async () => {
    const [c, entries] = await Promise.all([getCategory(categoryId), listHistory()]);
    setCategory(c);
    setPracticed(practicedItemIds(entries));
  }, [categoryId]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );
  useEffect(() => onHistoryChange(load), [load]);

  useLayoutEffect(() => {
    if (category) navigation.setOptions({ title: category.title });
  }, [category, navigation]);

  if (category === undefined) {
    return (
      <View style={[styles.screen, styles.center]}>
        <ActivityIndicator color={colors.primary} size="large" />
      </View>
    );
  }
  if (category === null) {
    return (
      <View style={styles.screen}>
        <EmptyState icon="book" title="카테고리를 찾을 수 없어요" action={{ title: '돌아가기', onPress: () => navigation.goBack() }} />
      </View>
    );
  }

  const p = categoryProgress(category, practiced);
  const next = nextItem(category, practiced);
  const practice = (item: CategoryItem) => navigation.navigate('Practice', { text: item.text, sentenceId: item.id, categoryId: category.id });
  const sound = category.sound;

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <FadeIn>
        <View style={styles.hero}>
          <GradientSurface style={styles.heroCard}>
            <Text style={styles.desc}>{category.description}</Text>
            <View style={styles.progressRow}>
              <ProgressBar style={styles.flex1} value={p.ratio} color={colors.yellow} trackColor={colors.onColorSoft} height={12} />
              <Text style={styles.count}>
                {p.done}/{p.total}
              </Text>
            </View>
            <Button3D
              size="lg"
              variant="white"
              title={next ? (p.done ? '이어서 연습' : '연습 시작') : '처음부터 다시'}
              subtitle={(next ?? category.items[0]).text}
              icon={<Icon name="mic" size={20} color={colors.primaryText} />}
              onPress={() => practice(next ?? category.items[0])}
            />
          </GradientSurface>
          {sound ? (
            <Button3D
              variant="accent"
              title="게임으로 연습"
              subtitle={`${SOUND_LABELS[sound]} 듣고 고르기`}
              icon={<Icon name="headphones" size={20} color={colors.textOnColor} />}
              onPress={() => navigation.navigate('GameListen', { sound })}
            />
          ) : null}
        </View>
      </FadeIn>

      {sound ? (
        <FadeIn index={1}>
          <TipCard sound={sound} variant="compact" />
        </FadeIn>
      ) : null}

      <FadeIn index={2}>
        <Text style={styles.section}>단어·문장 {category.items.length}개</Text>
        <View style={styles.list}>
          {category.items.map((item, i) => (
            <ItemRow key={item.id} item={item} index={i} done={practiced.has(item.id)} showSounds={!sound} onPress={() => practice(item)} />
          ))}
        </View>
      </FadeIn>
    </ScrollView>
  );
}

function ItemRow({ item, index, done, showSounds, onPress }: { item: CategoryItem; index: number; done: boolean; showSounds: boolean; onPress: () => void }) {
  const isWord = item.type === 'word';
  // 소리별 카테고리는 소리가 정해져 있으니 생략, 상황별은 많이 나오는 소리 2개
  const sounds = showSounds ? mainSoundsInText(item.text) : [];
  // 듣기 버튼은 카드(버튼) 안에 넣으면 버튼 중첩이 되므로 카드 위에 겹쳐 배치 (MyListScreen과 같은 방식)
  return (
    <View>
      <Card onPress={onPress} style={styles.itemCard} accessibilityLabel={`${item.text} 연습하기${done ? ', 연습함' : ''}`}>
        <View style={[styles.num, done && styles.numDone]}>
          {done ? <Icon name="check" size={16} color={colors.textOnColor} /> : <Text style={styles.numText}>{index + 1}</Text>}
        </View>
        <View style={[styles.flex1, styles.itemBody]}>
          <Text style={isWord ? styles.wordText : styles.sentenceText}>{item.text}</Text>
          {isWord ? <PhonemeText word={item.text} /> : null}
          {sounds.length ? (
            <View style={styles.tags}>
              {sounds.map((s) => (
                <Text key={s} style={styles.tag}>
                  {SOUND_LABELS[s]}
                </Text>
              ))}
            </View>
          ) : null}
        </View>
      </Card>
      <View style={styles.side} pointerEvents="box-none">
        <ListenControls text={item.text} showSpeed={false} size={40} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.backgroundTint },
  center: { alignItems: 'center', justifyContent: 'center' },
  content: { padding: spacing.lg, paddingBottom: spacing.xxl, gap: spacing.lg },
  flex1: { flex: 1 },

  hero: { gap: spacing.md },
  heroCard: { gap: spacing.md },
  desc: { fontSize: font.body, fontWeight: weight.heavy, color: colors.textOnColor },
  progressRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  // 장식 원 위에 놓일 수 있어 어두운 칸으로 대비 확보
  count: { fontSize: font.small, fontWeight: weight.heavy, color: colors.textOnColor, backgroundColor: colors.onColorDim, borderRadius: radius.pill, paddingHorizontal: spacing.sm, paddingVertical: 2, overflow: 'hidden' },

  section: { marginBottom: spacing.md, fontSize: font.title, fontWeight: weight.heavy, color: colors.text },
  list: { gap: spacing.md },
  itemCard: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingRight: 68 },
  num: {
    width: 30,
    height: 30,
    borderRadius: 15,
    borderWidth: 2,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  numDone: { backgroundColor: colors.good, borderColor: colors.good },
  numText: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.textSub },
  itemBody: { gap: 4 },
  wordText: { fontSize: font.h2, fontFamily: enFont.heavy, color: colors.text },
  sentenceText: { fontSize: font.body + 1, lineHeight: 23, fontFamily: enFont.bold, color: colors.text },
  tags: { flexDirection: 'row', flexWrap: 'wrap', gap: 4 },
  tag: {
    fontSize: font.tiny,
    fontWeight: weight.heavy,
    color: colors.primaryText,
    backgroundColor: colors.primarySoft,
    paddingHorizontal: spacing.sm,
    paddingVertical: 1,
    borderRadius: radius.pill,
    overflow: 'hidden',
  },
  side: { position: 'absolute', right: spacing.lg, top: 0, bottom: DEPTH, justifyContent: 'center' },
});
