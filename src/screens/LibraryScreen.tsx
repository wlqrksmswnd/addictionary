import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect, useNavigation } from '@react-navigation/native';
import type { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { listCategories, nextItem } from '../api/categories';
import { categoryProgress, listHistory, onHistoryChange, practicedItemIds, weakSounds, type PracticeAttempt } from '../api/history';
import { listItems } from '../api/items';
import { Button3D } from '../components/ui/Button3D';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/EmptyState';
import { FadeIn } from '../components/ui/FadeIn';
import { GradientSurface } from '../components/ui/GradientSurface';
import { Icon } from '../components/ui/Icon';
import { ProgressBar } from '../components/ui/ProgressBar';
import { SOUND_IPA } from '../constants/sounds';
import { colors, DEPTH, enFont, font, radius, spacing, weight } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';
import type { Category, SoundPairId } from '../types/api';

type Data = {
  categories: Category[];
  practiced: Set<string>;
  weak: SoundPairId[];
  myCount: number;
  /** 게임·발음 검사 기록이 하나라도 있는지 (없으면 첫 실행 안내) */
  hasHistory: boolean;
  /** 가장 최근에 연습한 카테고리 */
  lastCategoryId?: string;
};

type LoadState = { status: 'loading' } | { status: 'error' } | { status: 'ready'; data: Data };

/**
 * 학습 탭 — 미리 만든 카테고리(소리별·상황별) + 내 문장(직접 추가).
 * 카테고리는 지금 앱 안 임시 데이터, 백엔드 완성 후 GET /categories (src/api/categories.ts).
 */
export function LibraryScreen() {
  const navigation = useNavigation<NativeStackNavigationProp<RootStackParamList>>();
  const [state, setState] = useState<LoadState>({ status: 'loading' });

  const load = useCallback(async () => {
    try {
      const [categories, entries, items] = await Promise.all([listCategories(), listHistory(), listItems()]);
      setState({
        status: 'ready',
        data: {
          categories,
          practiced: practicedItemIds(entries),
          weak: weakSounds(entries).map((w) => w.id),
          myCount: items.length,
          hasHistory: entries.length > 0,
          // listHistory는 최신순
          lastCategoryId: entries.find((e): e is PracticeAttempt => e.kind === 'practice' && !!e.categoryId)?.categoryId,
        },
      });
    } catch (e) {
      console.warn('학습 탭 불러오기 실패', e);
      setState({ status: 'error' });
    }
  }, []);

  // 내 문장 추가 후 돌아올 때, 연습 기록이 생길 때 새로 계산
  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );
  useEffect(() => onHistoryChange(load), [load]);

  if (state.status === 'loading') {
    return (
      <View style={[styles.screen, styles.center]}>
        <ActivityIndicator color={colors.primary} size="large" />
      </View>
    );
  }

  if (state.status === 'error') {
    return (
      <View style={[styles.screen, styles.center, styles.errorWrap]}>
        <EmptyState
          icon="close"
          tone="poor"
          title="불러오지 못했어요"
          body="학습 기록을 읽지 못했어요. 잠시 후 다시 시도해 주세요."
          action={{
            title: '다시 시도',
            variant: 'secondary',
            onPress: () => {
              setState({ status: 'loading' });
              load();
            },
          }}
        />
      </View>
    );
  }

  const { data } = state;
  const open = (c: Category) => navigation.navigate('Category', { categoryId: c.id });
  const goGame = () => navigation.popTo('MainTabs', { screen: 'Game', params: {} });
  const isDone = (c: Category) => {
    const p = categoryProgress(c, data.practiced);
    return p.done === p.total;
  };
  // 약한 소리 카테고리를 앞으로, 다 한 카테고리는 섹션 끝으로
  const rank = (c: Category) =>
    (isDone(c) ? 1000 : 0) + (c.sound && data.weak.includes(c.sound) ? data.weak.indexOf(c.sound) : 99);
  const soundCats = data.categories.filter((c) => c.kind === 'sound').sort((a, b) => rank(a) - rank(b));
  const situationCats = data.categories.filter((c) => c.kind === 'situation').sort((a, b) => rank(a) - rank(b));

  // 이어서 하기: 최근 카테고리(남은 항목이 있으면) → 약한 소리 → 첫 소리 카테고리
  const last = data.categories.find((c) => c.id === data.lastCategoryId);
  const resume = (last && nextItem(last, data.practiced) ? last : null) ?? soundCats.find((c) => nextItem(c, data.practiced)) ?? null;
  const resumeItem = resume ? nextItem(resume, data.practiced) : null;

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <FadeIn>
        {/* 내 문장 — 직접 추가한 단어·문장 */}
        <View style={styles.myRow}>
          {/* Card의 style은 안쪽 면에 적용되므로 바깥 View로 너비를 나눔 */}
          <View style={styles.flex1}>
            <Card onPress={() => navigation.navigate('MyList')} style={styles.myCard} accessibilityLabel={`내 문장 ${data.myCount}개 보기`}>
              <View style={[styles.badge, styles.myBadge]}>
                <Icon name="book" size={24} color={colors.primaryText} />
              </View>
              <View style={styles.flex1}>
                <Text style={styles.cardTitle}>내 문장</Text>
                <Text style={styles.cardSub}>{data.myCount ? `직접 추가한 단어·문장 ${data.myCount}개` : '연습하고 싶은 문장을 직접 추가해요'}</Text>
              </View>
              <Icon name="chevronRight" size={18} color={colors.borderDark} />
            </Card>
          </View>
          <Pressable accessibilityRole="button" accessibilityLabel="단어·문장 추가" onPress={() => navigation.navigate('AddItem')}>
            {({ pressed }) => (
              <View style={[styles.add, pressed && styles.addPressed]}>
                <Icon name="plus" size={26} color={colors.textOnColor} />
              </View>
            )}
          </Pressable>
        </View>
      </FadeIn>

      {!data.hasHistory ? (
        // 첫 실행: 같은 카테고리를 두 번 보여주는 대신 홈 안내와 같은 흐름(게임으로 약한 소리 찾기)
        <FadeIn index={1}>
          <FirstRunBanner onGame={goGame} />
        </FadeIn>
      ) : resume && resumeItem ? (
        <FadeIn index={1}>
          <ResumeBanner
            category={resume}
            practiced={data.practiced}
            label={resume === last ? '이어서 하기' : data.weak.length ? '약한 소리부터' : '다음 카테고리'}
            nextText={resumeItem.text}
            onOpen={() => open(resume)}
            onStart={() => navigation.navigate('Practice', { text: resumeItem.text, sentenceId: resumeItem.id, categoryId: resume.id })}
          />
        </FadeIn>
      ) : null}

      <FadeIn index={2}>
        <Text style={styles.section}>소리별</Text>
        <Text style={styles.sectionSub}>한국인이 자주 틀리는 소리를 골라 연습해요{data.weak.length ? ' · 약한 소리부터' : ''}</Text>
        <View style={styles.list}>
          {soundCats.map((c) => (
            <CategoryCard key={c.id} category={c} practiced={data.practiced} weak={!!c.sound && data.weak.includes(c.sound)} onPress={() => open(c)} />
          ))}
        </View>
      </FadeIn>

      <FadeIn index={3}>
        <Text style={styles.section}>상황별</Text>
        <Text style={styles.sectionSub}>실제로 쓸 문장으로 연습해요</Text>
        <View style={styles.list}>
          {situationCats.map((c) => (
            <CategoryCard key={c.id} category={c} practiced={data.practiced} onPress={() => open(c)} />
          ))}
        </View>
      </FadeIn>
    </ScrollView>
  );
}

function FirstRunBanner({ onGame }: { onGame: () => void }) {
  return (
    <GradientSurface style={styles.banner}>
      <View>
        <View style={styles.bannerTag}>
          <Icon name="sparkle" size={13} color={colors.yellow} />
          <Text style={styles.bannerTagText}>처음이라면</Text>
        </View>
        <Text style={styles.bannerTitle}>약한 소리부터 찾아볼까요?</Text>
        <View style={styles.dimBox}>
          <Text style={styles.dimText}>게임 한 판(10문제)이면 헷갈리는 소리를 찾아서, 그 카테고리를 맨 위로 올려드려요.</Text>
        </View>
      </View>
      <Button3D
        title="게임 한 판 하기"
        variant="white"
        icon={<Icon name="headphones" size={18} color={colors.primaryText} />}
        onPress={onGame}
      />
    </GradientSurface>
  );
}

function ResumeBanner({
  category,
  practiced,
  label,
  nextText,
  onOpen,
  onStart,
}: {
  category: Category;
  practiced: Set<string>;
  label: string;
  nextText: string;
  onOpen: () => void;
  onStart: () => void;
}) {
  const p = categoryProgress(category, practiced);
  return (
    <GradientSurface style={styles.banner}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${category.title} 카테고리 보기`} onPress={onOpen}>
        <View style={styles.bannerTag}>
          <Icon name="sparkle" size={13} color={colors.yellow} />
          <Text style={styles.bannerTagText}>{label}</Text>
        </View>
        <Text style={styles.bannerTitle}>{category.title}</Text>
        <View style={styles.progressRow}>
          <ProgressBar style={styles.flex1} value={p.ratio} color={colors.yellow} trackColor={colors.onColorSoft} height={10} />
          <Text style={styles.bannerCount}>
            {p.done}/{p.total}
          </Text>
        </View>
        {/* 장식 원 위에 놓일 수 있는 작은 흰 글자 → 어두운 칸 (DESIGN.md) */}
        <View style={[styles.dimBox, styles.nextBox]}>
          <Text style={styles.dimLabel}>다음</Text>
          <Text style={styles.nextText} numberOfLines={2}>
            {nextText}
          </Text>
        </View>
      </Pressable>
      <Button3D title={p.done ? '이어서 연습' : '연습 시작'} variant="white" icon={<Icon name="mic" size={18} color={colors.primaryText} />} onPress={onStart} />
    </GradientSurface>
  );
}

function CategoryCard({
  category,
  practiced,
  weak,
  onPress,
}: {
  category: Category;
  practiced: Set<string>;
  weak?: boolean;
  onPress: () => void;
}) {
  const p = categoryProgress(category, practiced);
  const complete = p.done === p.total;
  const words = category.items.filter((i) => i.type === 'word').length;
  const sentences = category.items.length - words;
  const makeup = [words ? `단어 ${words}` : null, sentences ? `문장 ${sentences}` : null].filter(Boolean).join(' · ');
  const status = complete ? '모두 연습함' : p.done ? `${p.total}개 중 ${p.done}개 연습함` : `${makeup}, 아직 연습 전`;

  return (
    <Card
      onPress={onPress}
      style={[styles.catCard, weak && styles.weakCard]}
      accessibilityLabel={`${category.title}${weak ? ', 약한 소리' : ''}, ${status}`}
    >
      <View style={[styles.badge, category.sound ? styles.soundBadge : styles.situationBadge]}>
        {category.sound ? (
          <Text style={styles.ipa} numberOfLines={1}>
            {SOUND_IPA[category.sound]}
          </Text>
        ) : (
          <Icon name={category.icon ?? 'chat'} size={24} color={colors.accentDark} />
        )}
      </View>
      <View style={[styles.flex1, styles.catBody]}>
        <View style={styles.titleRow}>
          <Text style={styles.cardTitle} numberOfLines={1}>
            {category.title}
          </Text>
          {weak ? <Text style={styles.weakTag}>약한 소리</Text> : null}
          {complete ? <Icon name="check" size={16} color={colors.good} /> : null}
        </View>
        <Text style={styles.cardSub} numberOfLines={1}>
          {category.description}
        </Text>
        {p.done === 0 ? (
          // 아직 시작 전이면 빈 막대 대신 구성 정보
          <Text style={styles.makeup}>{makeup}</Text>
        ) : (
          <View style={styles.progressRow}>
            <ProgressBar style={styles.flex1} value={p.ratio} color={complete ? colors.good : colors.primary} height={8} />
            <Text style={styles.count}>
              {p.done}/{p.total}
            </Text>
          </View>
        )}
      </View>
      <Icon name="chevronRight" size={18} color={colors.borderDark} />
    </Card>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.backgroundTint },
  center: { alignItems: 'center', justifyContent: 'center' },
  errorWrap: { padding: spacing.xl },
  content: { padding: spacing.lg, paddingBottom: spacing.xxl },
  flex1: { flex: 1 },

  myRow: { flexDirection: 'row', alignItems: 'stretch', gap: spacing.md },
  myCard: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingVertical: spacing.md },
  myBadge: { backgroundColor: colors.primarySoft, borderColor: colors.primaryEdgeOnWhite },
  add: {
    width: 64,
    height: 76,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: radius.card,
    backgroundColor: colors.primary,
    borderBottomWidth: DEPTH,
    borderBottomColor: colors.primaryDark,
  },
  addPressed: { borderBottomWidth: 0, marginTop: DEPTH },

  section: { marginTop: spacing.xl, fontSize: font.title, fontWeight: weight.heavy, color: colors.text },
  sectionSub: { marginTop: 2, marginBottom: spacing.md, fontSize: font.small, color: colors.textSub },
  list: { gap: spacing.md },

  catCard: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingVertical: spacing.md },
  weakCard: { borderColor: colors.accent, borderBottomColor: colors.accentDark },
  badge: { width: 52, height: 52, borderRadius: radius.chip, borderWidth: 2, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 2 },
  soundBadge: { backgroundColor: colors.accentSoft, borderColor: colors.accentEdgeSoft },
  // 상황별: 흰 면 + 연보라 테두리 (노랑은 보상 전용이라 쓰지 않음)
  situationBadge: { backgroundColor: colors.surface, borderColor: colors.accentEdgeSoft },
  ipa: { fontSize: font.title, fontWeight: weight.heavy, color: colors.accentDark, letterSpacing: 0.5 },

  banner: { marginTop: spacing.lg, gap: spacing.lg },
  bannerTag: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    gap: spacing.xs,
    backgroundColor: colors.accentDeep,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
  },
  bannerTagText: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.textOnColor },
  bannerTitle: { marginTop: spacing.md, marginBottom: spacing.sm, fontSize: font.h2, fontWeight: weight.heavy, color: colors.textOnColor },
  // 장식 원 위에 놓일 수 있어 어두운 칸으로 대비 확보
  bannerCount: { fontSize: font.small, fontWeight: weight.heavy, color: colors.textOnColor, backgroundColor: colors.onColorDim, borderRadius: radius.pill, paddingHorizontal: spacing.sm, paddingVertical: 2, overflow: 'hidden' },
  dimBox: { backgroundColor: colors.onColorDim, borderRadius: radius.chip, paddingHorizontal: spacing.md, paddingVertical: spacing.sm },
  dimText: { fontSize: font.small, lineHeight: 19, fontWeight: weight.bold, color: colors.textOnColor },
  nextBox: { marginTop: spacing.md, gap: 2 },
  dimLabel: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.textOnColor },
  nextText: { fontSize: font.body, lineHeight: 21, fontFamily: enFont.bold, color: colors.textOnColor },

  catBody: { gap: 3 },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  cardTitle: { flexShrink: 1, fontSize: font.body + 1, fontWeight: weight.heavy, color: colors.text },
  cardSub: { fontSize: font.caption, color: colors.textSub },
  makeup: { marginTop: 2, fontSize: font.caption, fontWeight: weight.heavy, color: colors.primaryText },
  weakTag: {
    fontSize: font.caption,
    fontWeight: weight.heavy,
    color: colors.accentDark,
    backgroundColor: colors.accentSoft,
    paddingHorizontal: spacing.sm,
    paddingVertical: 1,
    borderRadius: radius.pill,
    overflow: 'hidden',
  },
  progressRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, marginTop: 2 },
  count: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.textSub, minWidth: 34, textAlign: 'right' },
});
