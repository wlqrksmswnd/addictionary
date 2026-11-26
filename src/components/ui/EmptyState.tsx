import type { ReactNode } from 'react';
import { StyleSheet, Text, View, type StyleProp, type ViewStyle } from 'react-native';
import { colors, font, spacing, weight } from '../../constants/theme';
import { Button3D, type Button3DVariant } from './Button3D';
import { Icon, type IconName } from './Icon';

export type EmptyTone = 'primary' | 'accent' | 'yellow' | 'poor';

const TONES: Record<EmptyTone, { fg: string; bg: string; ring: string }> = {
  primary: { fg: colors.primary, bg: colors.primarySoft, ring: colors.primaryEdgeOnWhite },
  accent: { fg: colors.accentDark, bg: colors.accentSoft, ring: colors.accentEdgeSoft },
  yellow: { fg: colors.yellowDark, bg: colors.yellowSoft, ring: colors.yellow },
  poor: { fg: colors.poor, bg: colors.poorSoft, ring: colors.poor },
};

type Props = {
  icon: IconName;
  title: string;
  body?: string;
  tone?: EmptyTone;
  /** 설명 아래 추가 내용 (칩, 카드 등) */
  children?: ReactNode;
  action?: { title: string; onPress: () => void; variant?: Button3DVariant };
  style?: StyleProp<ViewStyle>;
};

/** 빈 상태·준비 중·오류 공통 화면: 동그란 아이콘 + 굵은 제목 + 설명 + 선택 버튼 */
export function EmptyState({ icon, title, body, tone = 'primary', children, action, style }: Props) {
  const t = TONES[tone];
  return (
    <View style={[styles.wrap, style]}>
      <View style={[styles.circle, { backgroundColor: t.bg, borderColor: t.ring }]}>
        <Icon name={icon} size={48} color={t.fg} />
      </View>
      <Text style={styles.title}>{title}</Text>
      {body ? <Text style={styles.body}>{body}</Text> : null}
      {children}
      {action ? (
        <Button3D title={action.title} variant={action.variant ?? 'primary'} onPress={action.onPress} style={styles.action} />
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: 'center', gap: spacing.sm, paddingVertical: spacing.xl },
  circle: {
    width: 104,
    height: 104,
    borderRadius: 52,
    borderWidth: 2,
    borderBottomWidth: 6,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.md,
  },
  title: { fontSize: font.h2 - 2, fontWeight: weight.heavy, color: colors.text, textAlign: 'center' },
  body: { fontSize: font.body, lineHeight: 22, color: colors.textSub, textAlign: 'center' },
  action: { marginTop: spacing.md, alignSelf: 'stretch' },
});
