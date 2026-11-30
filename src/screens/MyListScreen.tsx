import { useCallback, useState } from 'react';
import { ActivityIndicator, Alert, FlatList, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect, useNavigation } from '@react-navigation/native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { deleteItem, listItems } from '../api/items';
import { ListenControls } from '../components/ui/ListenControls';
import { PhonemeText } from '../components/ui/PhonemeText';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/EmptyState';
import { Icon } from '../components/ui/Icon';
import { colors, DEPTH, enFont, font, radius, scoreColors, spacing, weight } from '../constants/theme';
import type { StudyItem, StudyItemType } from '../types/api';

type Filter = 'all' | StudyItemType;

const FILTERS: { key: Filter; label: string }[] = [
  { key: 'all', label: '전체' },
  { key: 'word', label: '단어' },
  { key: 'sentence', label: '문장' },
];

/** 2.5 내 문장 — 클래스카드식 카드 목록 + 플로팅 추가 버튼 */
export function MyListScreen() {
  const navigation = useNavigation();
  // 스택 화면이라 하단 탭이 없음 → Android 시스템 내비게이션 바(edge-to-edge) 높이만큼 띄움
  const { bottom: bottomInset } = useSafeAreaInsets();
  const [items, setItems] = useState<StudyItem[] | null>(null);
  const [filter, setFilter] = useState<Filter>('all');

  // 추가 화면에서 돌아올 때마다 새로 불러오기
  useFocusEffect(
    useCallback(() => {
      let alive = true;
      listItems().then((list) => alive && setItems(list));
      return () => {
        alive = false;
      };
    }, []),
  );

  const goAdd = () => navigation.navigate('AddItem');
  const goPractice = (item: StudyItem) => navigation.navigate('Practice', { sentenceId: item.id, text: item.text });

  const remove = (item: StudyItem) => {
    const doDelete = async () => {
      await deleteItem(item.id);
      setItems((prev) => prev?.filter((i) => i.id !== item.id) ?? null);
    };
    const message = `'${item.text}'을(를) 목록에서 지울까요?`;
    if (Platform.OS === 'web') {
      if (window.confirm(message)) doDelete();
      return;
    }
    Alert.alert('삭제할까요?', message, [
      { text: '취소', style: 'cancel' },
      { text: '삭제', style: 'destructive', onPress: doDelete },
    ]);
  };

  if (items === null) {
    return (
      <View style={[styles.screen, styles.center]}>
        <ActivityIndicator color={colors.primary} size="large" />
      </View>
    );
  }

  const counts = {
    all: items.length,
    word: items.filter((i) => i.type === 'word').length,
    sentence: items.filter((i) => i.type === 'sentence').length,
  };
  const visible = filter === 'all' ? items : items.filter((i) => i.type === filter);

  return (
    <View style={styles.screen}>
      <View style={styles.filters}>
        {FILTERS.map((f) => {
          const active = f.key === filter;
          return (
            <Pressable
              key={f.key}
              accessibilityRole="tab"
              accessibilityState={{ selected: active }}
              onPress={() => setFilter(f.key)}
              style={[styles.filter, active && styles.filterActive]}
            >
              <Text style={[styles.filterText, active && styles.filterTextActive]}>
                {f.label} {counts[f.key]}
              </Text>
            </Pressable>
          );
        })}
      </View>

      <FlatList
        data={visible}
        keyExtractor={(i) => i.id}
        contentContainerStyle={[styles.listContent, { paddingBottom: 120 + bottomInset }]}
        ItemSeparatorComponent={() => <View style={{ height: spacing.md }} />}
        ListEmptyComponent={<ListEmpty filter={filter} onAdd={goAdd} />}
        ListFooterComponent={
          visible.length > 0 ? <Text style={styles.credit}>발음기호: CMU 발음 사전 · 원어민 음성: Wikimedia Commons (CC BY-SA) · 그 외 음성: Google TTS(키 있을 때) 또는 기기 TTS</Text> : undefined
        }
        renderItem={({ item }) => <ItemCard item={item} onPress={() => goPractice(item)} onDelete={() => remove(item)} />}
      />

      {/* 플로팅 추가 버튼 */}
      <Pressable accessibilityRole="button" accessibilityLabel="단어·문장 추가" onPress={goAdd} style={[styles.fabWrap, { bottom: spacing.xl + bottomInset }]}>
        {({ pressed }) => (
          <View style={[styles.fab, pressed && { backgroundColor: colors.primaryDark }]}>
            <Icon name="plus" size={28} color={colors.textOnColor} />
          </View>
        )}
      </Pressable>
    </View>
  );
}

function ItemCard({ item, onPress, onDelete }: { item: StudyItem; onPress: () => void; onDelete: () => void }) {
  const isWord = item.type === 'word';
  const score = item.lastScore;
  const c = score !== undefined ? scoreColors(score) : null;

  // 재생·삭제 버튼은 카드(버튼) 안에 넣으면 버튼 중첩이 되므로 카드 위에 겹쳐 배치
  return (
    <View>
      <Card
        onPress={onPress}
        style={[styles.card, styles.cardWithControls]}
        accessibilityLabel={`${item.text} 연습하기`}
      >
      <View style={styles.cardMain}>
        <View style={styles.typeRow}>
          <Text style={[styles.typeTag, isWord ? styles.typeWord : styles.typeSentence]}>{isWord ? '단어' : '문장'}</Text>
          {c && score !== undefined ? (
            <Text style={[styles.score, { color: c.text, backgroundColor: c.bg }]}>{score}점</Text>
          ) : (
            <Text style={styles.unscored}>아직 연습 전</Text>
          )}
        </View>
        <Text style={isWord ? styles.wordText : styles.sentenceText} numberOfLines={isWord ? 1 : 2}>
          {item.text}
        </Text>
        {isWord ? <PhonemeText word={item.text} fallbackIpa={item.ipa} /> : null}
      </View>
      </Card>

      <View style={styles.cardSide} pointerEvents="box-none">
        {/* 단어는 원어민 음성(없으면 TTS), 문장은 TTS */}
        <ListenControls text={item.text} audioUrl={isWord ? item.audioUrl : undefined} showSpeed={false} size={40} />
        <Pressable accessibilityRole="button" accessibilityLabel={`${item.text} 삭제`} onPress={onDelete} hitSlop={8} style={styles.trash}>
          <Icon name="trash" size={20} color={colors.textSub} />
        </Pressable>
      </View>
    </View>
  );
}

function ListEmpty({ filter, onAdd }: { filter: Filter; onAdd: () => void }) {
  const what = filter === 'word' ? '단어' : filter === 'sentence' ? '문장' : '단어·문장';
  return (
    <EmptyState
      icon="book"
      title={`아직 추가한 ${what}이 없어요`}
      body="연습하고 싶은 영어 단어나 문장을 추가해 보세요."
      action={{ title: `${what} 추가하기`, onPress: onAdd }}
    />
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.backgroundTint },
  center: { alignItems: 'center', justifyContent: 'center' },

  filters: { flexDirection: 'row', gap: spacing.sm, paddingHorizontal: spacing.lg, paddingTop: spacing.md, paddingBottom: spacing.sm },
  filter: {
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.sm,
    borderRadius: radius.pill,
    borderWidth: 2,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  filterActive: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  filterText: { fontSize: font.small, fontWeight: weight.heavy, color: colors.textSub },
  filterTextActive: { color: colors.primaryText },

  listContent: { padding: spacing.lg }, // paddingBottom은 하단 안전 영역을 더해 화면에서 지정
  card: { flexDirection: 'row', alignItems: 'center' },
  cardWithControls: { paddingRight: 112 },
  cardMain: { flex: 1, gap: spacing.xs },
  typeRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  typeTag: { fontSize: font.caption, fontWeight: weight.heavy, paddingHorizontal: spacing.sm, paddingVertical: 2, borderRadius: radius.pill, overflow: 'hidden' },
  typeWord: { color: colors.accentDark, backgroundColor: colors.accentSoft },
  typeSentence: { color: colors.primaryText, backgroundColor: colors.primarySoft },
  score: { fontSize: font.caption, fontWeight: weight.heavy, paddingHorizontal: spacing.sm, paddingVertical: 2, borderRadius: radius.pill, overflow: 'hidden' },
  unscored: { fontSize: font.caption, fontWeight: weight.bold, color: colors.textSub },
  wordText: { fontSize: font.h2 + 2, fontFamily: enFont.heavy, color: colors.text },
  sentenceText: { fontSize: font.title, lineHeight: 25, fontFamily: enFont.bold, color: colors.text },
  cardSide: {
    position: 'absolute',
    right: spacing.lg,
    top: 0,
    bottom: DEPTH,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  trash: { padding: spacing.xs },

  credit: { marginTop: spacing.xl, fontSize: font.caption, color: colors.textSub, textAlign: 'center' },


  fabWrap: { position: 'absolute', right: spacing.xl, bottom: spacing.xl },
  fab: {
    width: 60,
    height: 60,
    borderRadius: 30,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.primary,
    // 동그란 버튼은 아래 테두리 입체가 초승달처럼 보여서 평평한 원으로 둠 (누르면 진한 색)
  },
});
