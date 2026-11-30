import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Image, Pressable, ScrollView, StyleSheet, Switch, Text, View } from 'react-native';
import Constants from 'expo-constants';
import { useNavigation } from '@react-navigation/native';
import { LoginCancelledError } from '../api/auth';
import { clearHistory } from '../api/history';
import { clearItems } from '../api/items';
import { DAILY_GOAL_RANGE, resetSettings, SLOW_RATE_OPTIONS, updateSettings, useSettings } from '../api/settings';
import { speak, stopSpeaking, ttsProviderName, ttsSourceLabel } from '../api/tts';
import { ServerAddressRow } from '../components/ServerAddressRow';
import { useAuth } from '../auth/AuthProvider';
import { Button3D } from '../components/ui/Button3D';
import { Card } from '../components/ui/Card';
import { Icon } from '../components/ui/Icon';
import { Toast } from '../components/ui/Toast';
import { colors, font, radius, spacing, weight } from '../constants/theme';
import { confirm } from '../utils/confirm';

/** 개발용 화면(컴포넌트 미리보기)은 .env에 EXPO_PUBLIC_SHOW_DEV_TOOLS=1일 때만 — 시연(Expo Go)은 개발 모드라 __DEV__로는 못 숨김 */
const SHOW_DEV_TOOLS = process.env.EXPO_PUBLIC_SHOW_DEV_TOOLS === '1';
/** 느리게 듣기 속도 들어보기 예문 */
const SLOW_PREVIEW_TEXT = 'think, sink';

/** 설정 — 계정, 학습, 데이터, 정보 */
export function SettingsScreen() {
  const auth = useAuth();
  const settings = useSettings();
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const navigation = useNavigation();
  const flashTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // 화면을 떠나면 안내 타이머·들어보기 음성 정리
  useEffect(
    () => () => {
      if (flashTimer.current) clearTimeout(flashTimer.current);
      stopSpeaking();
    },
    [],
  );

  if (auth.status !== 'signedIn') return null;
  const { user } = auth.session;
  const isGuest = user.provider === 'guest';

  const flash = (text: string) => {
    if (flashTimer.current) clearTimeout(flashTimer.current);
    setMessage(text);
    flashTimer.current = setTimeout(() => setMessage(null), 2500);
  };

  const previewSlow = () => {
    speak(SLOW_PREVIEW_TEXT, settings.slowRate, {
      onStart: () => setPreviewing(true),
      onEnd: () => setPreviewing(false),
    });
    setPreviewing(true);
  };

  const loginFromGuest = async () => {
    setBusy(true);
    try {
      await auth.signInWithGoogle();
      flash('Google 계정으로 로그인했어요.');
    } catch (e) {
      if (!(e instanceof LoginCancelledError)) {
        console.warn('Google 로그인 실패', e);
        flash('로그인하지 못했어요. 잠시 후 다시 시도해 주세요.');
      }
    } finally {
      setBusy(false);
    }
  };

  const onSignOut = async () => {
    const ok = await confirm({
      title: isGuest ? '둘러보기를 끝낼까요?' : '로그아웃할까요?',
      message: isGuest ? '처음 화면으로 돌아가요. 이 기기에 저장된 기록은 그대로 남아요.' : '다시 로그인하면 기록을 이어서 볼 수 있어요.',
      confirmText: isGuest ? '끝내기' : '로그아웃',
    });
    if (ok) await auth.signOut();
  };

  const onDeleteAccount = async () => {
    const ok = await confirm({
      title: '회원 탈퇴',
      message: '계정과 서버에 저장된 학습 기록이 모두 삭제되고 되돌릴 수 없어요. 탈퇴할까요?',
      confirmText: '탈퇴',
      destructive: true,
    });
    if (!ok) return;
    try {
      await auth.deleteAccount();
    } catch (e) {
      console.warn('회원 탈퇴 실패', e);
      flash('탈퇴하지 못했어요. 잠시 후 다시 시도해 주세요.');
    }
  };

  const onClearItems = async () => {
    const ok = await confirm({
      title: '내 단어·문장 모두 지우기',
      message: '이 기기에 저장된 단어·문장이 모두 삭제되고 되돌릴 수 없어요.',
      confirmText: '모두 지우기',
      destructive: true,
    });
    if (!ok) return;
    await clearItems();
    flash('내 단어·문장을 모두 지웠어요.');
  };

  const onClearHistory = async () => {
    const ok = await confirm({
      title: '학습 기록 지우기',
      message: '게임·발음 검사 기록과 연속 학습 일수가 모두 삭제되고 되돌릴 수 없어요.',
      confirmText: '기록 지우기',
      destructive: true,
    });
    if (!ok) return;
    await clearHistory();
    flash('학습 기록을 지웠어요.');
  };

  const onResetSettings = async () => {
    const ok = await confirm({ title: '설정 초기화', message: '학습 설정을 처음 값으로 되돌릴까요?', confirmText: '초기화' });
    if (!ok) return;
    await resetSettings();
    flash('설정을 처음 값으로 되돌렸어요.');
  };

  const accountSub = isGuest
    ? '로그인하지 않았어요 · 기록이 이 기기에만 저장돼요'
    : user.demo
      ? '데모 계정 (서버 연결 전)'
      : `Google 계정${user.email ? ` · ${user.email}` : ''}`;

  return (
    <View style={styles.screen}>
    <ScrollView style={styles.flex1} contentContainerStyle={styles.content}>

      {/* 계정 */}
      <Card style={styles.account}>
        <View style={styles.accountRow}>
          {user.avatarUrl ? (
            <Image source={{ uri: user.avatarUrl }} style={styles.avatar} accessibilityIgnoresInvertColors />
          ) : (
            <View style={[styles.avatar, isGuest && styles.avatarGuest]}>
              <Text style={styles.avatarText}>{isGuest ? '?' : user.name.slice(0, 1)}</Text>
            </View>
          )}
          <View style={styles.flex1}>
            <Text style={styles.accountName}>{user.name}</Text>
            <Text style={styles.accountSub}>{accountSub}</Text>
          </View>
        </View>
        {isGuest ? (
          <Button3D title="Google로 로그인" subtitle="기록을 계정에 저장하려면" onPress={loginFromGuest} disabled={busy} />
        ) : null}
      </Card>

      {/* 학습 */}
      <Section title="학습">
        <Row label="오늘 목표" hint={'게임 한 판이나\n발음 검사 한 번이 1회'}>
          <Stepper
            value={settings.dailyGoal}
            min={DAILY_GOAL_RANGE.min}
            max={DAILY_GOAL_RANGE.max}
            unit="회"
            label="오늘 목표"
            onChange={(dailyGoal) => updateSettings({ dailyGoal })}
          />
        </Row>
        <Divider />
        {/* ttsSourceLabel()('기계 음성'·'AI 음성')은 받침으로 끝나서 '으로' */}
        <Row label="느리게 듣기 속도" hint={`${ttsSourceLabel()}으로 천천히 읽어줘요`} vertical>
          <View style={styles.segment}>
            {SLOW_RATE_OPTIONS.map((rate) => {
              const active = settings.slowRate === rate;
              return (
                <Pressable
                  key={rate}
                  accessibilityRole="radio"
                  accessibilityState={{ selected: active }}
                  accessibilityLabel={`${rate}배`}
                  onPress={() => updateSettings({ slowRate: rate })}
                  style={[styles.segmentItem, active && styles.segmentActive]}
                >
                  <Text style={[styles.segmentText, active && styles.segmentTextActive]}>{rate}x</Text>
                </Pressable>
              );
            })}
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`${settings.slowRate}배 속도로 들어보기`}
              onPress={previewSlow}
              style={({ pressed }) => [styles.previewBtn, previewing && styles.previewActive, pressed && styles.pressed]}
            >
              <Icon name="speaker" size={20} color={previewing ? colors.textOnColor : colors.accentDeep} />
            </Pressable>
          </View>
        </Row>
        <Divider />
        <Row label="버튼 진동" hint="버튼을 누를 때 짧게 진동">
          <Switch
            value={settings.haptics}
            onValueChange={(haptics) => updateSettings({ haptics })}
            trackColor={{ true: colors.primary, false: colors.border }}
            thumbColor={colors.surface}
            // 웹(react-native-web)은 켜졌을 때 손잡이 색을 따로 받음
            {...({ activeThumbColor: colors.surface } as object)}
            accessibilityLabel="버튼 진동"
          />
        </Row>
        <Divider />
        <LinkRow label="학습 설정 처음 값으로" onPress={onResetSettings} />
      </Section>

      {/* 데이터 */}
      <Section title="데이터">
        <LinkRow label="내 단어·문장 모두 지우기" danger onPress={onClearItems} />
        <Divider />
        <LinkRow label="학습 기록 지우기" danger onPress={onClearHistory} />
      </Section>

      {/* 정보 */}
      <Section title="정보">
        <Row label="버전">
          <Text style={styles.value}>{Constants.expoConfig?.version ?? '-'}</Text>
        </Row>
        {/* 서버 주소는 빌드에 들어가 있어서 일반 사용자에겐 숨김. 데모 계정(Expo Go·개발용)에서만 바꿀 수 있게 */}
        {user.demo ? (
          <>
            <Divider />
            <ServerAddressRow />
          </>
        ) : null}
        {SHOW_DEV_TOOLS ? (
          <>
            <Divider />
            <LinkRow label="컴포넌트 미리보기 (개발용)" onPress={() => navigation.navigate('DesignPreview')} />
          </>
        ) : null}
        <Divider />
        <View style={styles.credits}>
          <Text style={styles.creditTitle}>데이터 출처</Text>
          <Text style={styles.creditText}>발음기호: CMU 발음 사전</Text>
          <Text style={styles.creditText}>원어민 음성: Wiktionary (CC BY-SA)</Text>
          <Text style={styles.creditText}>사전 정보: Free Dictionary API (Wiktionary)</Text>
          <Text style={styles.creditText}>읽어주기: {ttsProviderName()}</Text>
        </View>
      </Section>

      {/* 계정 관리 */}
      <Section title="계정">
        <LinkRow label={isGuest ? '둘러보기 끝내기' : '로그아웃'} onPress={onSignOut} />
        {!isGuest ? (
          <>
            <Divider />
            <LinkRow label="회원 탈퇴" danger onPress={onDeleteAccount} />
          </>
        ) : null}
      </Section>
    </ScrollView>
    <Toast message={message} />
    </View>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <View style={styles.section}>
      <Text style={styles.sectionTitle}>{title}</Text>
      <Card style={styles.sectionCard}>{children}</Card>
    </View>
  );
}

function Row({ label, hint, vertical, children }: { label: string; hint?: string; vertical?: boolean; children: ReactNode }) {
  return (
    <View style={[styles.row, vertical && styles.rowVertical]}>
      <View style={vertical ? undefined : styles.flex1}>
        <Text style={styles.rowLabel}>{label}</Text>
        {hint ? <Text style={styles.rowHint}>{hint}</Text> : null}
      </View>
      {children}
    </View>
  );
}

function LinkRow({ label, danger, onPress }: { label: string; danger?: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => [styles.row, pressed && styles.pressed]}>
      <Text style={[styles.flex1, styles.rowLabel, danger && styles.danger]}>{label}</Text>
      <Icon name="chevronRight" size={18} color={danger ? colors.poorText : colors.borderDark} />
    </Pressable>
  );
}

function Divider() {
  return <View style={styles.divider} />;
}

function Stepper({
  value,
  min,
  max,
  unit,
  label,
  onChange,
}: {
  value: number;
  min: number;
  max: number;
  unit: string;
  /** 읽어주기용 이름 (예: 오늘 목표) */
  label: string;
  onChange: (v: number) => void;
}) {
  const btn = (delta: number, label: string, disabled: boolean) => (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${label} ${delta > 0 ? '늘리기' : '줄이기'}, 지금 ${value}${unit}`}
      disabled={disabled}
      onPress={() => onChange(value + delta)}
      style={({ pressed }) => [styles.stepBtn, disabled && styles.stepDisabled, pressed && styles.pressed]}
    >
      <Text style={[styles.stepBtnText, disabled && styles.stepDisabledText]}>{label}</Text>
    </Pressable>
  );
  return (
    <View style={styles.stepper}>
      {btn(-1, '−', value <= min)}
      <Text style={styles.stepValue} accessibilityLiveRegion="polite">
        {value}
        {unit}
      </Text>
      {btn(1, '+', value >= max)}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.backgroundTint },
  content: { padding: spacing.lg, paddingBottom: spacing.xxl * 2 },
  flex1: { flex: 1 },
  pressed: { opacity: 0.6 },


  account: { gap: spacing.lg },
  accountRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  avatar: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarGuest: { backgroundColor: colors.borderDark },
  avatarText: { fontSize: font.h2, fontWeight: weight.heavy, color: colors.textOnColor },
  accountName: { fontSize: font.title + 2, fontWeight: weight.heavy, color: colors.text },
  accountSub: { marginTop: 2, fontSize: font.small, color: colors.textSub },

  section: { marginTop: spacing.xl },
  sectionTitle: { fontSize: font.small, fontWeight: weight.heavy, color: colors.textSub, marginBottom: spacing.sm, marginLeft: spacing.xs },
  sectionCard: { paddingVertical: spacing.xs, paddingHorizontal: spacing.lg },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingVertical: spacing.md, minHeight: 52 },
  rowVertical: { flexDirection: 'column', alignItems: 'stretch', gap: spacing.sm },
  rowLabel: { fontSize: font.body + 1, fontWeight: weight.bold, color: colors.text },
  rowHint: { marginTop: 2, fontSize: font.caption, color: colors.textSub },
  danger: { color: colors.poorText },
  value: { fontSize: font.body, fontWeight: weight.bold, color: colors.textSub },
  divider: { height: 1, backgroundColor: colors.border },

  stepper: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  stepBtn: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepBtnText: { fontSize: font.title + 2, fontWeight: weight.heavy, color: colors.primaryText, lineHeight: 22 },
  stepDisabled: { backgroundColor: colors.surfaceAlt },
  stepDisabledText: { color: colors.disabledText },
  stepValue: { minWidth: 52, textAlign: 'center', fontSize: font.body + 1, fontWeight: weight.heavy, color: colors.text },

  segment: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  previewBtn: {
    width: 44,
    height: 44,
    borderRadius: 22,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.primaryEdgeOnWhite, // 듣기 버튼(ListenControls)과 같은 면
  },
  previewActive: { backgroundColor: colors.accentDark },
  segmentItem: {
    flex: 1,
    alignItems: 'center',
    paddingVertical: spacing.sm + 2,
    borderRadius: radius.chip,
    borderWidth: 2,
    borderColor: colors.border,
  },
  segmentActive: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  segmentText: { fontSize: font.body, fontWeight: weight.heavy, color: colors.textSub },
  segmentTextActive: { color: colors.primaryText },

  credits: { paddingVertical: spacing.md, gap: 2 },
  creditTitle: { fontSize: font.body + 1, fontWeight: weight.bold, color: colors.text, marginBottom: spacing.xs },
  creditText: { fontSize: font.small, color: colors.textSub },
});
