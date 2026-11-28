import type { ReactNode } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { EmptyState, type EmptyTone } from '../components/ui/EmptyState';
import type { IconName } from '../components/ui/Icon';
import { colors, font, radius, spacing, weight } from '../constants/theme';

type Props = {
  title: string;
  body?: string;
  icon?: IconName;
  tone?: EmptyTone;
  /** 설명 아래 추가 내용 (받은 문장 카드, 선택한 소리 칩 등) */
  children?: ReactNode;
};

/** 아직 구현 전인 화면 — "준비 중" 배지 + EmptyState */
export function PlaceholderScreen({ title, body, icon = 'sparkle', tone = 'primary', children }: Props) {
  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <View style={styles.badge}>
        <Text style={styles.badgeText}>준비 중</Text>
      </View>
      <EmptyState icon={icon} tone={tone} title={title} body={body ?? '곧 만나요! 조금만 기다려 주세요.'}>
        {children ? <View style={styles.extra}>{children}</View> : null}
      </EmptyState>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  content: { flexGrow: 1, justifyContent: 'center', padding: spacing.xl },
  badge: {
    alignSelf: 'center',
    backgroundColor: colors.yellowSoft,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
  },
  badgeText: { fontSize: font.caption, fontWeight: weight.heavy, color: colors.fairText },
  extra: { alignSelf: 'stretch', marginTop: spacing.md },
});
