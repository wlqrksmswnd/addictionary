import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import type { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors, font, radius, spacing, weight } from '../constants/theme';
import { useTodayStats } from '../hooks/useTodayStats';
import type { RootStackParamList } from '../navigation/types';
import { Icon } from './ui/Icon';
import { LogoMark } from './ui/LogoMark';

type Props = {
  /** 탭 제목. 없으면 로고 (홈) */
  title?: string;
};

/**
 * 네 탭 공통 상단 바: 왼쪽 제목(홈은 로고), 오른쪽 연속 일수·오늘 목표·설정.
 * 탭을 바꿔도 높이·위치가 같고, 어느 탭에서든 목표 진행과 설정에 닿는다.
 * (하위 화면 — 설정·카테고리 등 — 은 내비게이션 기본 헤더 + 뒤로가기)
 */
export function AppTopBar({ title }: Props) {
  const navigation = useNavigation<NativeStackNavigationProp<RootStackParamList>>();
  const insets = useSafeAreaInsets();
  const stats = useTodayStats();

  const streakOn = !!stats && stats.streak > 0;
  const goalDone = !!stats && stats.done >= stats.target;

  return (
    <View style={[styles.bar, { paddingTop: insets.top + spacing.sm }]}>
      <View style={styles.left}>
        {title ? (
          <Text style={styles.title} accessibilityRole="header" numberOfLines={1}>
            {title}
          </Text>
        ) : (
          <LogoMark size={36} />
        )}
      </View>

      {stats ? (
        <View style={styles.right}>
          <Pill
            icon="flame"
            iconColor={streakOn ? colors.yellow : colors.disabledDark}
            text={`${stats.streak}일`}
            textColor={streakOn ? colors.yellowDark : colors.textSub}
            label={`${stats.streak}일 연속 연습. 눌러서 학습 기록 보기`}
            onPress={() => navigation.popTo('MainTabs', { screen: 'History' })}
          />
          <Pill
            icon="target"
            iconColor={goalDone ? colors.good : colors.accent}
            text={`${Math.min(stats.done, stats.target)}/${stats.target}회`}
            textColor={goalDone ? colors.goodText : colors.accentDark}
            label={`오늘 목표 ${stats.target}회 중 ${stats.done}회 완료. 눌러서 목표 바꾸기`}
            onPress={() => navigation.navigate('Settings')}
          />
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="설정"
            hitSlop={8}
            onPress={() => navigation.navigate('Settings')}
            style={({ pressed }) => [styles.gear, pressed && styles.pressed]}
          >
            <Icon name="gear" size={24} color={colors.textSub} />
          </Pressable>
        </View>
      ) : null}
    </View>
  );
}

function Pill({
  icon,
  iconColor,
  text,
  textColor,
  label,
  onPress,
}: {
  icon: 'flame' | 'target';
  iconColor: string;
  text: string;
  textColor: string;
  label: string;
  onPress: () => void;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      hitSlop={6}
      onPress={onPress}
      style={({ pressed }) => [styles.pill, pressed && styles.pillPressed]}
    >
      <Icon name={icon} size={20} color={iconColor} />
      <Text style={[styles.pillText, { color: textColor }]}>{text}</Text>
    </Pressable>
  );
}

const BAR_CONTENT = 44;

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.sm,
    backgroundColor: colors.background,
    borderBottomWidth: 2,
    borderBottomColor: colors.border,
  },
  left: { flex: 1, height: BAR_CONTENT, justifyContent: 'center' },
  title: { fontSize: font.h2, fontWeight: weight.heavy, color: colors.text },
  right: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  pill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 3,
    height: 36,
    paddingHorizontal: spacing.sm,
    borderRadius: radius.pill,
  },
  pillPressed: { backgroundColor: colors.track },
  pillText: { fontSize: font.small + 1, fontWeight: weight.heavy },
  gear: { marginLeft: spacing.xs, padding: spacing.xs },
  pressed: { opacity: 0.6 },
});
