import { useEffect, useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { getCategory, nextItem } from '../api/categories';
import { listHistory, practicedItemIds } from '../api/history';
import { Button3D } from '../components/ui/Button3D';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/EmptyState';
import { GradientSurface } from '../components/ui/GradientSurface';
import { Icon } from '../components/ui/Icon';
import { ListenControls } from '../components/ui/ListenControls';
import { MyVoiceButton } from '../components/ui/MyVoiceButton';
import { ScoreGauge } from '../components/ui/ScoreGauge';
import { TipCard } from '../components/ui/TipCard';
import { SOUND_LABELS } from '../constants/sounds';
import { colors, enFont, font, radius, scoreColors, spacing, weight } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';
import type { CategoryItem, PhonemeScore, SoundPairId, WordScore } from '../types/api';

type Props = NativeStackScreenProps<RootStackParamList, 'Result'>;

const caption = (score: number) => (score >= 80 ? '훌륭해요' : score >= 50 ? '좋아요, 조금만 더!' : '다시 해봐요');

/** 2.3 발음 검사 결과 (+ 2.4 음소 상세 시트). 지금은 예시 결과 */
export function ResultScreen({ navigation, route }: Props) {
  const { text, audioUri, result, categoryId, sentenceId } = route.params;
  const insets = useSafeAreaInsets();
  const [openWord, setOpenWord] = useState<WordScore | null>(null);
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
          body={'녹음이 너무 짧거나 소리가 작았어요.\n조용한 곳에서 문장 전체를 읽어주세요.'}
          action={{ title: '다시 녹음', onPress: () => navigation.goBack() }}
        />
      </ScrollView>
    );
  }

  // 틀린 소리: 목표 소리 중 60점 미만, 낮은 순 3개
  const mistakes = result.words
    .flatMap((w) => w.phonemes.filter((p) => p.sound && p.score < 60).map((p) => ({ word: w, p })))
    .sort((a, b) => a.p.score - b.p.score)
    .slice(0, 3);

  // 가장 많이 틀린 소리 → 게임 연결
  const counts = new Map<SoundPairId, number>();
  mistakes.forEach(({ p }) => p.sound && counts.set(p.sound, (counts.get(p.sound) ?? 0) + 1));
  const focus = [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0];

  return (
    <View style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        {result.isMock ? (
          <View style={styles.mockBadge}>
            <Icon name="sparkle" size={14} color={colors.fairText} />
            <Text style={styles.mockText}>예시 결과 · 실제 녹음을 채점한 점수가 아니에요</Text>
          </View>
        ) : null}

        <GradientSurface variant="soft" raised={false} style={styles.gauge}>
          <ScoreGauge
            score={result.score}
            isReference={result.isReference}
            caption={result.score !== null ? caption(result.score) : undefined}
          />
        </GradientSurface>

        <Text style={styles.section}>단어별 결과</Text>
        <Card style={styles.words}>
          <View style={styles.wordWrap}>
            {result.words.map((w, i) => {
              const c = w.score !== null ? scoreColors(w.score) : null;
              return (
                <Pressable
                  key={`${w.text}-${i}`}
                  accessibilityRole="button"
                  accessibilityLabel={`${w.text}${w.score !== null ? ` ${w.score}점` : ''}, 자세히 보기`}
                  disabled={w.phonemes.length === 0}
                  onPress={() => setOpenWord(w)}
                  style={({ pressed }) => [
                    styles.wordChip,
                    c ? { backgroundColor: c.bg, borderColor: c.fg } : styles.wordChipNone,
                    pressed && styles.pressed,
                  ]}
                >
                  <Text style={[styles.wordText, c ? { color: c.text } : null]}>{w.text}</Text>
                </Pressable>
              );
            })}
          </View>
          <Text style={styles.wordHint}>단어를 누르면 소리별 점수와 교정법을 볼 수 있어요</Text>
        </Card>

        {mistakes.length > 0 ? (
          <>
            <Text style={styles.section}>고쳐볼 소리</Text>
            <View style={styles.mistakes}>
              {mistakes.map(({ word, p }, i) => (
                <Card key={i} onPress={() => setOpenWord(word)} style={styles.mistake}>
                  <View style={styles.mistakeHead}>
                    <Text style={styles.mistakeWord}>{word.text.replace(/[^A-Za-z'-]/g, '')}</Text>
                    <Text style={styles.mistakeTag}>{SOUND_LABELS[p.sound!]}</Text>
                  </View>
                  <Text style={styles.mistakeBody}>
                    /{p.ipa}/ 소리가 {p.heard ? (p.heard === '(빠짐)' ? '빠진 것처럼' : `/${p.heard}/처럼`) : '약하게'} 들렸어요
                  </Text>
                </Card>
              ))}
            </View>
            {focus ? (
              <Button3D
                style={styles.gameButton}
                variant="accent"
                title="게임으로 연습"
                subtitle={`${SOUND_LABELS[focus]} 듣고 고르기`}
                icon={<Icon name="headphones" size={20} color={colors.textOnColor} />}
                onPress={() => navigation.navigate('GameListen', { sound: focus })}
              />
            ) : null}
          </>
        ) : null}

        <Text style={styles.section}>비교해서 듣기</Text>
        <Card style={styles.compare}>
          {audioUri ? <MyVoiceButton uri={audioUri} /> : null}
          <ListenControls text={text} showSource size={44} />
        </Card>
      </ScrollView>

      <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.lg }]}>
        <Button3D style={styles.flex1} variant={next ? 'secondary' : 'primary'} title="다시 녹음" onPress={() => navigation.goBack()} />
        {next ? <Button3D style={styles.flex1} title="다음 문장" onPress={() => goNext(next)} /> : null}
      </View>

      <PhonemeSheet word={openWord} isMock={result.isMock} onClose={() => setOpenWord(null)} />
    </View>
  );
}

/** 2.4 음소 상세 — 단어의 소리별 점수 + 틀린 소리 교정법 */
function PhonemeSheet({ word, isMock, onClose }: { word: WordScore | null; isMock: boolean; onClose: () => void }) {
  const insets = useSafeAreaInsets();
  const clean = word?.text.replace(/[^A-Za-z'-]/g, '') ?? '';
  const worst = word?.phonemes.filter((p) => p.sound).sort((a, b) => a.score - b.score)[0];

  return (
    <Modal visible={!!word} transparent animationType="slide" onRequestClose={onClose}>
      <Pressable style={styles.scrim} onPress={onClose} accessibilityLabel="닫기" />
      <View style={[styles.sheet, { paddingBottom: insets.bottom + spacing.lg }]}>
        {word ? (
          <ScrollView contentContainerStyle={styles.sheetContent}>
            <View style={styles.sheetHead}>
              <View style={styles.flex1}>
                <Text style={styles.sheetWord}>{clean}</Text>
                {word.score !== null ? (
                  <Text style={[styles.sheetScore, { color: scoreColors(word.score).text }]}>{word.score}점</Text>
                ) : null}
              </View>
              <ListenControls text={clean} size={44} />
            </View>

            {isMock ? <Text style={styles.sheetMock}>예시 결과예요. AI 채점이 연결되면 실제 녹음으로 판단해요.</Text> : null}

            <View style={styles.chips}>
              {word.phonemes.map((p, i) => (
                <PhonemeChip key={i} p={p} />
              ))}
            </View>

            {word.phonemes
              .filter((p) => p.score < 60)
              .map((p, i) => (
                <Text key={i} style={styles.heard}>
                  기대한 소리 <Text style={styles.heardStrong}>/{p.ipa}/</Text> →{' '}
                  {p.heard === '(빠짐)' ? '소리가 빠짐' : <Text style={styles.heardWrong}>/{p.heard ?? '?'}/</Text>}
                </Text>
              ))}

            {worst?.sound ? <TipCard sound={worst.sound} /> : null}
            <Button3D title="닫기" variant="secondary" onPress={onClose} />
          </ScrollView>
        ) : null}
      </View>
    </Modal>
  );
}

function PhonemeChip({ p }: { p: PhonemeScore }) {
  const c = scoreColors(p.score);
  return (
    <View style={[styles.chip, { backgroundColor: c.bg, borderColor: c.fg }]}>
      <Text style={[styles.chipIpa, { color: c.text }]}>{p.ipa}</Text>
      <Text style={styles.chipScore}>{p.score}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  content: { padding: spacing.lg, paddingBottom: spacing.xxl },
  flex1: { flex: 1 },
  pressed: { opacity: 0.7 },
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
  gauge: { alignItems: 'center', marginTop: spacing.lg },
  section: { marginTop: spacing.xl, marginBottom: spacing.md, fontSize: font.title, fontWeight: weight.heavy, color: colors.text },
  words: { gap: spacing.md },
  wordWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  wordChip: { borderWidth: 2, borderRadius: radius.chip, paddingHorizontal: spacing.md, paddingVertical: spacing.xs },
  wordChipNone: { backgroundColor: colors.surfaceAlt, borderColor: colors.border },
  wordText: { fontSize: font.title, fontFamily: enFont.heavy, color: colors.textSub },
  wordHint: { fontSize: font.caption, color: colors.textSub },
  mistakes: { gap: spacing.sm },
  gameButton: { marginTop: spacing.md },
  mistake: { gap: spacing.xs, paddingVertical: spacing.md },
  mistakeHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  mistakeWord: { fontSize: font.title, fontFamily: enFont.black, color: colors.text },
  mistakeTag: {
    fontSize: font.caption,
    fontWeight: weight.heavy,
    color: colors.primaryText,
    backgroundColor: colors.primarySoft,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.sm,
    paddingVertical: 2,
    overflow: 'hidden',
  },
  mistakeBody: { fontSize: font.small, color: colors.textSub },
  compare: { gap: spacing.md, alignItems: 'center' },
  footer: {
    flexDirection: 'row',
    gap: spacing.md,
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.md,
    borderTopWidth: 2,
    borderTopColor: colors.border,
    backgroundColor: colors.background,
  },

  scrim: { flex: 1, backgroundColor: colors.scrim },
  sheet: {
    maxHeight: '85%',
    backgroundColor: colors.background,
    borderTopLeftRadius: radius.card + 8,
    borderTopRightRadius: radius.card + 8,
  },
  sheetContent: { padding: spacing.xl, gap: spacing.lg },
  sheetHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  sheetWord: { fontSize: font.h1 + 4, fontFamily: enFont.black, color: colors.text },
  sheetScore: { fontSize: font.body, fontWeight: weight.heavy },
  sheetMock: { fontSize: font.caption, fontWeight: weight.bold, color: colors.fairText },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: { alignItems: 'center', minWidth: 48, borderWidth: 2, borderRadius: radius.chip, paddingVertical: spacing.xs, paddingHorizontal: spacing.sm },
  chipIpa: { fontSize: font.title + 2, fontWeight: weight.heavy },
  chipScore: { fontSize: font.caption, fontFamily: enFont.bold, color: colors.textSub },
  heard: { fontSize: font.body, color: colors.text },
  heardStrong: { fontWeight: weight.heavy, color: colors.goodText },
  heardWrong: { fontWeight: weight.heavy, color: colors.poorText },
});
