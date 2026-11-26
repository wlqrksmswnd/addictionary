import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { isSingleEnglishWord, lookupWord, WordNotFoundError } from '../api/dictionary';
import { addItem, countWords, detectType, MAX_CHARS, MAX_WORDS, normalizeText } from '../api/items';
import { Button3D } from '../components/ui/Button3D';
import { Card } from '../components/ui/Card';
import { ListenControls } from '../components/ui/ListenControls';
import { PhonemeText } from '../components/ui/PhonemeText';
import { cardBorder, colors, enFont, font, radius, spacing, weight } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';
import type { SoundPairId, WordLookup } from '../types/api';

type Props = NativeStackScreenProps<RootStackParamList, 'AddItem'>;

type Lookup =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'found'; data: WordLookup }
  | { status: 'notFound' }
  | { status: 'error'; message: string };

const LOOKUP_DELAY_MS = 500;
/** 영어 문자·숫자·공백·기본 문장부호만 허용 */
const INVALID_CHARS = /[^A-Za-z0-9\s.,!?'"’\-:;]/;

/** 2.5 단어·문장 추가 — 단어는 Free Dictionary로 발음기호·음성을 미리 보여줌 (뜻은 제공하지 않음) */
export function AddItemScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();
  const [text, setText] = useState('');
  const [lookup, setLookup] = useState<Lookup>({ status: 'idle' });
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const requestId = useRef(0);

  const normalized = normalizeText(text);
  const words = countWords(normalized);
  const type = detectType(normalized);
  const hasInvalidChars = INVALID_CHARS.test(normalized);
  const tooManyWords = words > MAX_WORDS;
  const isWordLookupable = type === 'word' && isSingleEnglishWord(normalized);

  // 단어 입력이 멈추면 사전 조회 (오래된 응답은 버림)
  useEffect(() => {
    const id = ++requestId.current;
    if (!isWordLookupable) {
      setLookup({ status: 'idle' });
      return;
    }
    setLookup({ status: 'loading' });
    const timer = setTimeout(async () => {
      try {
        const data = await lookupWord(normalized);
        if (id === requestId.current) setLookup({ status: 'found', data });
      } catch (e) {
        if (id !== requestId.current) return;
        if (e instanceof WordNotFoundError) setLookup({ status: 'notFound' });
        else setLookup({ status: 'error', message: e instanceof Error ? e.message : '사전 조회에 실패했어요.' });
      }
    }, LOOKUP_DELAY_MS);
    return () => clearTimeout(timer);
  }, [normalized, isWordLookupable]);

  let validation: string | null = null;
  if (hasInvalidChars) validation = '영어로만 입력해 주세요.';
  else if (tooManyWords) validation = `${MAX_WORDS}단어 이내로 입력해 주세요.`;
  else if (type === 'word' && words === 1 && !isSingleEnglishWord(normalized)) validation = '단어에는 영어 알파벳만 쓸 수 있어요.';

  const canSave = words > 0 && !validation && lookup.status !== 'loading' && !saving;

  const save = async (thenPractice: boolean) => {
    if (!canSave) return;
    setSaving(true);
    setSaveError(null);
    try {
      const found = lookup.status === 'found' ? lookup.data : undefined;
      const item = await addItem({ text: normalized, ipa: found?.ipa, audioUrl: found?.audioUrl });
      if (thenPractice) navigation.replace('Practice', { sentenceId: item.id, text: item.text });
      else navigation.goBack();
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : '저장하지 못했어요.');
      setSaving(false);
    }
  };

  return (
    <KeyboardAvoidingView style={styles.screen} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
        <Text style={styles.label}>연습할 영어 단어나 문장</Text>
        <TextInput
          style={[styles.input, validation && styles.inputError]}
          value={text}
          onChangeText={(t) => {
            setText(t);
            setSaveError(null);
          }}
          placeholder={'예: think\n예: I think it’s right.'}
          placeholderTextColor={colors.disabledText}
          multiline
          autoFocus
          autoCapitalize="none"
          autoCorrect={false}
          maxLength={MAX_CHARS}
          accessibilityLabel="연습할 영어 단어나 문장 입력"
        />
        <View style={styles.metaRow}>
          {words > 0 ? (
            <Text style={[styles.typeChip, type === 'word' ? styles.typeWord : styles.typeSentence]}>
              {type === 'word' ? '단어로 저장' : '문장으로 저장'}
            </Text>
          ) : (
            <View />
          )}
          <Text style={[styles.counter, tooManyWords && styles.counterOver]}>
            {words}/{MAX_WORDS}단어
          </Text>
        </View>
        {validation ? <Text style={styles.errorText}>{validation}</Text> : null}

        {/* 단어 미리보기 */}
        {isWordLookupable && !validation ? (
          <WordPreview
            lookup={lookup}
            text={normalized}
            // popTo: 모달을 닫고 기존 탭 화면으로 (navigate는 탭 화면을 하나 더 쌓음)
            onPressSound={(pair) => navigation.popTo('MainTabs', { screen: 'Game', params: { pair } })}
          />
        ) : null}

        {/* 문장 미리듣기 (기기 TTS) */}
        {type === 'sentence' && words > 0 && !validation ? (
          <Card style={[styles.preview, styles.sentencePreview]}>
            <Text style={styles.previewTitle}>미리 들어보기</Text>
            <ListenControls text={normalized} showSource size={48} />
            <Text style={styles.previewSub}>문장은 발음 검사에서 단어별로 채점돼요. 미국식 발음 기준이에요.</Text>
          </Card>
        ) : null}

        {saveError ? <Text style={[styles.errorText, styles.saveError]}>{saveError}</Text> : null}
      </ScrollView>

      <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.lg }]}>
        <Button3D title="저장" variant="secondary" disabled={!canSave} onPress={() => save(false)} style={styles.footerBtn} />
        <Button3D title="저장하고 연습" disabled={!canSave} onPress={() => save(true)} style={styles.footerBtnMain} />
      </View>
    </KeyboardAvoidingView>
  );
}

type PreviewProps = { lookup: Lookup; text: string; onPressSound: (pair: SoundPairId) => void };

function WordPreview({ lookup, text, onPressSound }: PreviewProps) {
  if (lookup.status === 'idle') return null;

  if (lookup.status === 'loading') {
    return (
      <Card style={styles.preview}>
        <ActivityIndicator color={colors.primary} />
        <Text style={styles.previewSub}>사전에서 발음을 찾는 중…</Text>
      </Card>
    );
  }

  // 사전에 없거나 조회 실패해도 발음기호(CMU 사전)와 TTS 듣기는 보여준다
  const found = lookup.status === 'found' ? lookup.data : undefined;
  const word = found?.word ?? text.toLowerCase();

  return (
    <Card style={[styles.preview, found && styles.previewFound]}>
      <View style={styles.previewRow}>
        <View style={styles.flex1}>
          <Text style={styles.previewWord}>{word}</Text>
          <PhonemeText word={word} fallbackIpa={found?.ipa} size="lg" showTags onPressSound={onPressSound} />
        </View>
        <ListenControls text={word} audioUrl={found?.audioUrl} showSource size={48} />
      </View>
      {lookup.status === 'notFound' ? (
        <Text style={styles.previewSub}>사전에 없는 단어예요. 철자를 확인해 주세요. 그대로 저장할 수도 있어요.</Text>
      ) : null}
      {lookup.status === 'error' ? <Text style={styles.previewSub}>{lookup.message} 저장은 할 수 있어요.</Text> : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  content: { padding: spacing.lg, paddingBottom: spacing.xxl },
  flex1: { flex: 1 },
  label: { fontSize: font.body, fontWeight: weight.heavy, color: colors.text, marginBottom: spacing.sm },
  input: {
    ...cardBorder,
    borderRadius: radius.card,
    minHeight: 120,
    padding: spacing.lg,
    fontSize: font.h2,
    lineHeight: 30,
    fontWeight: weight.bold,
    color: colors.text,
    backgroundColor: colors.surfaceAlt,
    textAlignVertical: 'top',
  },
  inputError: { borderColor: colors.poor },
  metaRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: spacing.sm },
  typeChip: { fontSize: font.caption, fontWeight: weight.heavy, paddingHorizontal: spacing.sm, paddingVertical: 3, borderRadius: radius.pill, overflow: 'hidden' },
  typeWord: { color: colors.accentDark, backgroundColor: colors.accentSoft },
  typeSentence: { color: colors.primaryText, backgroundColor: colors.primarySoft },
  counter: { fontSize: font.small, fontWeight: weight.bold, color: colors.textSub },
  counterOver: { color: colors.poorText },
  errorText: { marginTop: spacing.sm, fontSize: font.small, fontWeight: weight.bold, color: colors.poorText },
  saveError: { textAlign: 'center', marginTop: spacing.lg },

  preview: { marginTop: spacing.lg, gap: spacing.md, alignItems: 'center' },
  sentencePreview: { alignItems: 'center' },
  previewFound: { alignItems: 'stretch', borderColor: colors.accent, borderBottomColor: colors.accentDark },
  previewRow: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.md, alignSelf: 'stretch' },
  previewWord: { fontSize: font.h1, fontFamily: enFont.heavy, color: colors.text },
  previewTitle: { fontSize: font.body + 1, fontWeight: weight.heavy, color: colors.text },
  previewSub: { fontSize: font.small, color: colors.textSub, textAlign: 'center' },

  footer: {
    flexDirection: 'row',
    gap: spacing.md,
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.md,
    borderTopWidth: 2,
    borderTopColor: colors.border,
    backgroundColor: colors.background,
  },
  footerBtn: { flex: 1 },
  footerBtnMain: { flex: 1.6 },
});
