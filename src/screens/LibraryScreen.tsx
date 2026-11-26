import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect, useNavigation } from '@react-navigation/native';
import { listCategories, nextItem } from '../api/categories';
import { categoryProgress, listHistory, onHistoryChange, practicedItemIds, weakSounds, type PracticeAttempt } from '../api/history';
import { listItems } from '../api/items';
import { Button3D } from '../components/ui/Button3D';
import { Card } from '../components/ui/Card';
import { FadeIn } from '../components/ui/FadeIn';
import { GradientSurface } from '../components/ui/GradientSurface';
import { Icon } from '../components/ui/Icon';
import { ProgressBar } from '../components/ui/ProgressBar';
import { SOUND_LABELS } from '../constants/sounds';
import { colors, DEPTH, font, radius, spacing, weight } from '../constants/theme';
import type { Category, SoundPairId } from '../types/api';

type Data = {
  categories: Category[];
  practiced: Set<string>;
  weak: SoundPairId[];
  myCount: number;
  /** 가장 최근에 연습한 카테고리 */
  lastCategoryId?: string;
};

/**
 * 학습 탭 — 미리 만든 카테고리(소리별·상황별) + 내 문장(직접 추가).
 * 카테고리는 지금 앱 안 임시 데이터, 백엔드 완성 후 GET /categories (src/api/categories.ts).
 */
export function LibraryScreen() {
  const navigation = useNavigation();
  const [data, setData] = useState<Data | null>(null);

  const load = useCallback(async () => {
    const [categories, entries, items] = await Promise.all([listCategories(), listHistory(), listItems()]);
    setData({
      categories,
      practiced: practicedItemIds(entries),
      weak: weakSounds(entries).map((w) => w.id),
      myCount: items.length,
      // listHistory는 최신순
      lastCategoryId: entries.find((e): e is PracticeAttempt => e.kind === 'practice' && !!e.categoryId)?.categoryId,
    });
  }, []);

  // 내 문장 추가 후 돌아올 때, 연습 기록이 생길 때 새로 계산
  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );
  useEffect(() => onHistoryChange(load), [load]);

  if (!data) {
    return (
      <View style={[styles.screen, styles.center]}>
        <ActivityIndicator color={colors.primary} size="large" />
      </View>
    );
  }

  const open = (c: Category) => navigation.navigate('Category', { categoryId: c.id });
  // 약한 소리 카테고리를 앞으로
  const rank = (c: Category) => (c.sound && data.weak.includes(c.sound) ? data.weak.indexOf(c.sound) : 99);
  const soundCats = data.categories.filter((c) => c.kind === 'sound').sort((a, b) => rank(a) - rank(b));
  const situationCats = data.categories.filter((c) => c.kind === 'situation');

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

      {resume && resumeItem ? (
        <FadeIn index={1}>
          <ResumeBanner
            category={resume}
            practiced={data.practiced}
            label={resume === last ? '이어서 하기' : data.weak.length ? '약한 소리부터' : '여기서 시작해요'}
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
          {situationCats.map((c, i) => (
            <CategoryCard key={c.id} category={c} practiced={data.practiced} alt={i % 2 === 1} onPress={() => open(c)} />
          ))}
        </View>
      </FadeIn>
    </ScrollView>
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
        <Text style={styles.bannerNext} numberOfLines={2}>
          다음: {nextText}
        </Text>
      </Pressable>
      <Button3D title={p.done ? '이어서 연습' : '연습 시작'} variant="white" icon={<Icon name="mic" size={18} color={colors.primaryText} />} onPress={onStart} />
    </GradientSurface>
  );
}

function CategoryCard({
  category,
  practiced,
  weak,
  alt,
  onPress,
}: {
  category: Category;
  practiced: Set<string>;
  weak?: boolean;
  /** 상황별 배지 색 번갈아 (노랑 / 연보라) */
  alt?: boolean;
  onPress: () => void;
}) {
  const p = categoryProgress(category, practiced);
  const complete = p.done === p.total;
  return (
    <Card onPress={onPress} style={[styles.catCard, weak && styles.weakCard]} accessibilityLabel={`${category.title}, ${p.total}개 중 ${p.done}개 연습함`}>
      <View style={[styles.badge, category.sound ? styles.soundBadge : alt ? styles.situationBadgeAlt : styles.situationBadge]}>
        {category.sound ? (
          <Text style={styles.badgeText} numberOfLines={1} adjustsFontSizeToFit>
            {SOUND_LABELS[category.sound]}
          </Text>
        ) : (
          <Icon name={category.icon ?? 'chat'} size={24} color={alt ? colors.accentDark : colors.yellowDark} />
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
        <View style={styles.progressRow}>
          <ProgressBar style={styles.flex1} value={p.ratio} color={complete ? colors.good : colors.primary} height={8} />
          <Text style={styles.count}>
            {p.done}/{p.total}
          </Text>
        </View>
      </View>
      <Icon name="chevronRight" size={18} color={colors.borderDark} />
    </Card>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.backgroundTint },
  center: { alignItems: 'center', justifyContent: 'center' },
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
  badge: { width: 52, height: 52, borderRadius: radius.chip, borderWidth: 2, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 4 },
  soundBadge: { backgroundColor: colors.accentSoft, borderColor: colors.accentEdgeSoft },
  situationBadge: { backgroundColor: colors.yellowSoft, borderColor: colors.yellow },
  situationBadgeAlt: { backgroundColor: colors.accentSoft, borderColor: colors.lilac },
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
  bannerNext: { marginTop: spacing.sm, fontSize: font.small, fontWeight: weight.bold, color: colors.textOnColor },
  badgeText: { fontSize: font.body, fontWeight: weight.heavy, color: colors.accentDark },
  catBody: { gap: 3 },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  cardTitle: { flexShrink: 1, fontSize: font.body + 1, fontWeight: weight.heavy, color: colors.text },
  cardSub: { fontSize: font.caption, color: colors.textSub },
  weakTag: {
    fontSize: font.tiny,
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
