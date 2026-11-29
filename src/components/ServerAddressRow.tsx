import { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { DEFAULT_API_BASE_URL, getApiBaseUrl, getHealth, normalizeBaseUrl } from '../api/client';
import { updateSettings, useSettings } from '../api/settings';
import { colors, font, radius, spacing, weight } from '../constants/theme';

type Check = { state: 'idle' } | { state: 'checking' } | { state: 'ok'; text: string } | { state: 'fail'; text: string };

const MODEL_LABEL: Record<string, string> = {
  custom: '우리 AI 모델',
  public: '공개 모델(확인용)',
  mock: '예시 모델(mock)',
  fake: '예시 모델',
};

/**
 * 설정 → 서버 주소. APK는 빌드할 때 주소가 들어가는데 시연장에서는 PC의 Wi-Fi 주소가 바뀌므로 여기서 바꾼다.
 * 비우면 빌드할 때 넣은 기본 주소(EXPO_PUBLIC_API_BASE_URL).
 */
export function ServerAddressRow() {
  const { serverUrl } = useSettings();
  const [draft, setDraft] = useState(serverUrl);
  const [check, setCheck] = useState<Check>({ state: 'idle' });

  const save = async () => {
    const next = normalizeBaseUrl(draft);
    setDraft(next);
    await updateSettings({ serverUrl: next });
    if (!getApiBaseUrl()) {
      setCheck({ state: 'fail', text: '서버 주소가 없어요. 예: 192.168.0.10:8000' });
      return;
    }
    setCheck({ state: 'checking' });
    try {
      const h = await getHealth();
      const model = MODEL_LABEL[h.model_backend] ?? h.model_backend;
      setCheck(
        h.ready
          ? { state: 'ok', text: `연결됨 · ${model}` }
          : { state: 'ok', text: `연결됨 · ${model} 준비 중 (${h.model_status})` },
      );
    } catch (e) {
      setCheck({ state: 'fail', text: e instanceof Error ? e.message : '연결하지 못했어요.' });
    }
  };

  return (
    <View style={styles.wrap}>
      <Text style={styles.label}>서버 주소</Text>
      <Text style={styles.hint}>
        PC에서 npm run server 를 실행하면 나오는 주소. 비우면 기본값{DEFAULT_API_BASE_URL ? ` (${DEFAULT_API_BASE_URL})` : ''}
      </Text>
      <View style={styles.inputRow}>
        <TextInput
          value={draft}
          onChangeText={setDraft}
          onSubmitEditing={save}
          placeholder={DEFAULT_API_BASE_URL ?? 'http://192.168.0.10:8000'}
          placeholderTextColor={colors.disabledText}
          autoCapitalize="none"
          autoCorrect={false}
          keyboardType="url"
          returnKeyType="done"
          style={styles.input}
          accessibilityLabel="서버 주소"
        />
        <Pressable
          accessibilityRole="button"
          onPress={save}
          disabled={check.state === 'checking'}
          style={({ pressed }) => [styles.btn, pressed && styles.pressed]}
        >
          {check.state === 'checking' ? (
            <ActivityIndicator color={colors.textOnColor} />
          ) : (
            <Text style={styles.btnText}>연결 확인</Text>
          )}
        </Pressable>
      </View>
      {check.state === 'ok' || check.state === 'fail' ? (
        <Text style={[styles.status, check.state === 'fail' && styles.fail]} accessibilityLiveRegion="polite">
          {check.text}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { paddingVertical: spacing.md, gap: spacing.xs },
  label: { fontSize: font.body + 1, fontWeight: weight.bold, color: colors.text },
  hint: { fontSize: font.caption, color: colors.textSub },
  inputRow: { flexDirection: 'row', gap: spacing.sm, marginTop: spacing.xs },
  input: {
    flex: 1,
    minHeight: 44,
    paddingHorizontal: spacing.md,
    borderWidth: 2,
    borderColor: colors.border,
    borderRadius: radius.chip,
    fontSize: font.body,
    color: colors.text,
  },
  btn: {
    minHeight: 44,
    paddingHorizontal: spacing.md,
    borderRadius: radius.chip,
    backgroundColor: colors.primaryText,
    alignItems: 'center',
    justifyContent: 'center',
  },
  btnText: { fontSize: font.body, fontWeight: weight.heavy, color: colors.textOnColor },
  pressed: { opacity: 0.7 },
  status: { fontSize: font.small, fontWeight: weight.bold, color: colors.goodText },
  fail: { color: colors.poorText },
});
