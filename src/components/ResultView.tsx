import { useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useSegmentPlayer } from '../hooks/useSegmentPlayer';
import { SOUND_LABELS } from '../constants/sounds';
import { colors, enFont, font, radius, scoreColors, spacing, weight } from '../constants/theme';
import type { AssessResult, Intonation, PhonemeScore, SoundPairId, WordScore } from '../types/api';
import { PitchChart } from './PitchChart';
import { Button3D } from './ui/Button3D';
import { Card } from './ui/Card';
import { GradientSurface } from './ui/GradientSurface';
import { Icon } from './ui/Icon';
import { ListenControls } from './ui/ListenControls';
import { MyVoiceButton } from './ui/MyVoiceButton';
import { ScoreGauge } from './ui/ScoreGauge';
import { TipCard } from './ui/TipCard';

const caption = (score: number) => (score >= 80 ? '훌륭해요' : score >= 50 ? '좋아요, 조금만 더!' : '다시 해봐요');
const cleanWord = (w: string) => w.replace(/[^A-Za-z'-]/g, '');

type Props = {
  text: string;
  /** 내 녹음 (구간 재생·다시 듣기). 기록 상세에서 파일이 없으면 null */
  audioUri: string | null;
  /** status === 'ok' 인 결과 */
  result: AssessResult;
  /** 기록 상세: 게임 연결 버튼 숨김 */
  readOnly?: boolean;
  /** 점수 위에 붙일 줄 (기록 상세의 날짜 등) */
  header?: React.ReactNode;
};

/**
 * 2.3 발음 검사 결과 본문 (+ 2.4 음소 상세 시트). ResultScreen과 SessionDetailScreen(기록 상세)이 함께 쓴다.
 * 바닥 버튼(다시 녹음·다음 문장)은 화면 쪽에서 붙인다.
 */
export function ResultView({ text, audioUri, result, readOnly = false, header }: Props) {
  const navigation = useNavigation();
  const [openWord, setOpenWord] = useState<WordScore | null>(null);
  const segment = useSegmentPlayer(audioUri);

  // 틀린 소리: 목표 소리 중 60점 미만, 낮은 순 3개
  const mistakes = result.words
    .flatMap((w) => w.phonemes.filter((p) => p.sound && p.errorType !== 'insertion' && p.score < 60).map((p) => ({ word: w, p })))
    .sort((a, b) => a.p.score - b.p.score)
    .slice(0, 3);

  // 가장 많이 틀린 소리 → 게임 연결
  const counts = new Map<SoundPairId, number>();
  mistakes.forEach(({ p }) => p.sound && counts.set(p.sound, (counts.get(p.sound) ?? 0) + 1));
  const focus = [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0];

  const closeSheet = () => {
    segment.stop();
    setOpenWord(null);
  };

  return (
    <>
      <ScrollView contentContainerStyle={styles.content}>
        {header}
        {result.isMock ? (
          <View style={styles.mockBadge}>
            <Icon name="sparkle" size={14} color={colors.fairText} />
            <Text style={styles.mockText}>예시 결과 · 실제 AI 모델이 채점한 점수가 아니에요</Text>
          </View>
        ) : null}

        <GradientSurface variant="soft" raised={false} style={styles.gauge}>
          <ScoreGauge score={result.score} caption={result.score !== null ? caption(result.score) : undefined} />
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
          <Text style={styles.wordHint}>단어를 누르면 소리별 점수와 교정법, 내 발음 구간을 볼 수 있어요</Text>
        </Card>

        {mistakes.length > 0 ? (
          <>
            <Text style={styles.section}>고쳐볼 소리</Text>
            <View style={styles.mistakes}>
              {mistakes.map(({ word, p }, i) => (
                <Card key={i} onPress={() => setOpenWord(word)} style={styles.mistake}>
                  <View style={styles.mistakeHead}>
                    <Text style={styles.mistakeWord}>{cleanWord(word.text)}</Text>
                    <Text style={styles.mistakeTag}>{SOUND_LABELS[p.sound!]}</Text>
                  </View>
                  <Text style={styles.mistakeBody}>
                    /{p.ipa}/ 소리가 {p.heard ? (p.heard === '(빠짐)' ? '빠진 것처럼' : `/${p.heard}/처럼`) : '약하게'} 들렸어요
                  </Text>
                </Card>
              ))}
            </View>
            {focus && !readOnly ? (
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

        {result.intonation ? <IntonationCard intonation={result.intonation} /> : null}

        <Text style={styles.section}>비교해서 듣기</Text>
        <Card style={styles.compare}>
          {audioUri ? <MyVoiceButton uri={audioUri} /> : <Text style={styles.noAudio}>녹음 파일이 없어요</Text>}
          <ListenControls text={text} showSource size={44} />
        </Card>
      </ScrollView>

      <PhonemeSheet word={openWord} isMock={result.isMock} segment={segment} onClose={closeSheet} />
    </>
  );
}

function IntonationCard({ intonation }: { intonation: Intonation }) {
  const c = scoreColors(intonation.score);
  const refLabel = intonation.reference === 'native' ? '원어민' : 'AI 음성';
  return (
    <>
      <Text style={styles.section}>억양</Text>
      <Card style={styles.intonation}>
        <View style={styles.intonationHead}>
          <Text style={[styles.intonationScore, { color: c.text }]}>{intonation.score}점</Text>
          <Text style={styles.intonationNote}>
            {intonation.countsTowardTotal ? `${refLabel} 기준 · 총점에 들어가요` : `${refLabel} 기준 참고 점수 · 총점에 들어가지 않아요`}
          </Text>
        </View>
        <PitchChart refCurve={intonation.refCurve} userCurve={intonation.userCurve} refLabel={refLabel} />
      </Card>
    </>
  );
}

type Segment = ReturnType<typeof useSegmentPlayer>;

/** 2.4 음소 상세 — 단어의 소리별 점수 + 구간 듣기 + 틀린 소리 교정법 */
function PhonemeSheet({ word, isMock, segment, onClose }: { word: WordScore | null; isMock: boolean; segment: Segment; onClose: () => void }) {
  const insets = useSafeAreaInsets();
  const clean = cleanWord(word?.text ?? '');
  const worst = word?.phonemes.filter((p) => p.sound && p.errorType !== 'insertion').sort((a, b) => a.score - b.score)[0];
  const tips = [...new Set(word?.phonemes.map((p) => p.tip).filter((t): t is string => !!t) ?? [])];
  const canPlay = segment.available && !!word && word.endMs > word.startMs;
  const wordKey = 'word';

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

            {isMock ? <Text style={styles.sheetMock}>예시 결과예요. 실제 AI 모델이 연결되면 녹음으로 판단해요.</Text> : null}

            {canPlay ? (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`${clean} 내 발음 구간 듣기`}
                onPress={() => segment.playSegment(word.startMs, word.endMs, wordKey)}
                style={({ pressed }) => [styles.segmentBtn, segment.activeKey === wordKey && styles.segmentActive, pressed && styles.pressed]}
              >
                <Icon name="mic" size={18} color={segment.activeKey === wordKey ? colors.textOnColor : colors.poorText} />
                <Text style={[styles.segmentText, segment.activeKey === wordKey && styles.segmentTextActive]}>이 단어 내 발음 듣기</Text>
              </Pressable>
            ) : null}

            <View style={styles.chips}>
              {word.phonemes.map((p, i) => (
                <PhonemeChip
                  key={i}
                  p={p}
                  active={segment.activeKey === `p${i}`}
                  onPress={canPlay && p.endMs > p.startMs ? () => segment.playSegment(p.startMs, p.endMs, `p${i}`) : undefined}
                />
              ))}
            </View>
            {canPlay ? <Text style={styles.chipHint}>소리를 누르면 그 부분만 들려줘요</Text> : null}

            {word.phonemes
              .filter((p) => p.score < 60 || p.errorType)
              .map((p, i) => (
                <Text key={i} style={styles.heard}>
                  {p.errorType === 'insertion' ? (
                    <>
                      없는 소리 <Text style={styles.heardWrong}>/{p.ipa}/</Text>를 덧붙였어요
                    </>
                  ) : (
                    <>
                      기대한 소리 <Text style={styles.heardStrong}>/{p.ipa}/</Text> →{' '}
                      {p.heard === '(빠짐)' ? '소리가 빠짐' : p.heard ? <Text style={styles.heardWrong}>/{p.heard}/</Text> : '약하게 들림'}
                    </>
                  )}
                </Text>
              ))}

            {tips.map((t, i) => (
              <View key={i} style={styles.serverTip}>
                <Icon name="sparkle" size={16} color={colors.primaryText} />
                <Text style={styles.serverTipText}>{t}</Text>
              </View>
            ))}

            {worst?.sound ? <TipCard sound={worst.sound} /> : null}
            <Button3D title="닫기" variant="secondary" onPress={onClose} />
          </ScrollView>
        ) : null}
      </View>
    </Modal>
  );
}

function PhonemeChip({ p, active, onPress }: { p: PhonemeScore; active: boolean; onPress?: () => void }) {
  const c = scoreColors(p.score);
  const inserted = p.errorType === 'insertion';
  return (
    <Pressable
      accessibilityRole={onPress ? 'button' : undefined}
      accessibilityLabel={`${inserted ? '덧붙인 소리 ' : ''}${p.ipa} ${p.score}점${onPress ? ', 듣기' : ''}`}
      disabled={!onPress}
      onPress={onPress}
      style={({ pressed }) => [
        styles.chip,
        { backgroundColor: c.bg, borderColor: c.fg },
        inserted && styles.chipInserted,
        active && { backgroundColor: c.fg },
        pressed && styles.pressed,
      ]}
    >
      <Text style={[styles.chipIpa, { color: active ? colors.textOnColor : c.text }]}>
        {inserted ? '+' : ''}
        {p.ipa}
      </Text>
      <Text style={[styles.chipScore, active && { color: colors.textOnColor }]}>{p.score}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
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
  intonation: { gap: spacing.md },
  intonationHead: { gap: 2 },
  intonationScore: { fontSize: font.h2, fontFamily: enFont.black },
  intonationNote: { fontSize: font.caption, fontWeight: weight.bold, color: colors.textSub },
  compare: { gap: spacing.md, alignItems: 'center' },
  noAudio: { fontSize: font.small, color: colors.textSub },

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
  segmentBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    alignSelf: 'flex-start',
    minHeight: 44,
    paddingHorizontal: spacing.lg,
    borderRadius: radius.pill,
    backgroundColor: colors.poorSoft,
  },
  segmentActive: { backgroundColor: colors.poor },
  segmentText: { fontSize: font.small, fontWeight: weight.heavy, color: colors.poorText },
  segmentTextActive: { color: colors.textOnColor },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: { alignItems: 'center', minWidth: 48, minHeight: 48, borderWidth: 2, borderRadius: radius.chip, paddingVertical: spacing.xs, paddingHorizontal: spacing.sm },
  chipInserted: { borderStyle: 'dashed' },
  chipIpa: { fontSize: font.title + 2, fontWeight: weight.heavy },
  chipScore: { fontSize: font.caption, fontFamily: enFont.bold, color: colors.textSub },
  chipHint: { marginTop: -spacing.sm, fontSize: font.caption, color: colors.textSub },
  heard: { fontSize: font.body, color: colors.text },
  heardStrong: { fontWeight: weight.heavy, color: colors.goodText },
  heardWrong: { fontWeight: weight.heavy, color: colors.poorText },
  serverTip: {
    flexDirection: 'row',
    gap: spacing.sm,
    padding: spacing.md,
    borderRadius: radius.chip,
    backgroundColor: colors.primarySoft,
  },
  serverTipText: { flex: 1, fontSize: font.small, color: colors.text, lineHeight: 20 },
});
