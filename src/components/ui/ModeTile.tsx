import { Pressable, StyleSheet, Text, View, type StyleProp, type ViewStyle } from 'react-native';
import { colors, DEPTH, font, radius, spacing, weight } from '../../constants/theme';
import { tapHaptic } from '../../utils/haptics';
import { Icon, type IconName } from './Icon';

export type ModeTone = 'primary' | 'accent' | 'yellow' | 'good';

const TONES: Record<ModeTone, { face: string; edge: string; soft: string; text: string }> = {
  primary: { face: colors.primary, edge: colors.primaryDark, soft: colors.primarySoft, text: colors.primaryText },
  accent: { face: colors.accentDark, edge: colors.accentDeep, soft: colors.accentSoft, text: colors.accentDark },
  yellow: { face: colors.yellow, edge: colors.yellowDark, soft: colors.yellowSoft, text: colors.fairText },
  good: { face: colors.good, edge: colors.goodDark, soft: colors.goodSoft, text: colors.goodText },
};

type Props = {
  icon: IconName;
  title: string;
  subtitle?: string;
  tone?: ModeTone;
  onPress?: () => void;
  /** 잠김 (모델 준비 전 말하기 모드 등) */
  locked?: boolean;
  badge?: string;
  style?: StyleProp<ViewStyle>;
};

/** 학습 모드 타일 (클래스카드식 격자). 2열로 배치: 부모에 flexDirection row + gap, 타일에 flex: 1 */
export function ModeTile({ icon, title, subtitle, tone = 'primary', onPress, locked, badge, style }: Props) {
  const t = TONES[tone];
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${title}${subtitle ? `, ${subtitle}` : ''}${locked ? ', 준비 중' : ''}`}
      accessibilityState={{ disabled: locked }}
      disabled={locked || !onPress}
      onPressIn={tapHaptic}
      onPress={onPress}
      style={style}
    >
      {({ pressed }) => (
        <View
          style={[
            styles.tile,
            { borderBottomWidth: pressed ? 2 : DEPTH + 2, marginTop: pressed ? DEPTH : 0 },
            locked && styles.locked,
          ]}
        >
          <View style={[styles.iconBox, { backgroundColor: locked ? colors.disabled : t.face, borderBottomColor: locked ? colors.disabledDark : t.edge }]}>
            <Icon name={icon} size={30} color={locked ? colors.disabledText : colors.textOnColor} />
          </View>
          <Text style={[styles.title, locked && styles.lockedText]}>{title}</Text>
          {subtitle ? <Text style={styles.subtitle}>{subtitle}</Text> : null}
          {badge || locked ? (
            <View style={[styles.badge, { backgroundColor: locked ? colors.surfaceAlt : t.soft }]}>
              <Text style={[styles.badgeText, { color: locked ? colors.textSub : t.text }]}>{locked ? '준비 중' : badge}</Text>
            </View>
          ) : null}
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  tile: {
    aspectRatio: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.xs,
    padding: spacing.md,
    backgroundColor: colors.surface,
    borderWidth: 2,
    borderColor: colors.border,
    borderBottomColor: colors.borderDark,
    borderRadius: radius.card + 4,
  },
  locked: { backgroundColor: colors.surfaceAlt },
  iconBox: {
    width: 60,
    height: 60,
    borderRadius: radius.card,
    borderBottomWidth: DEPTH,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.xs,
  },
  title: { fontSize: font.title, fontWeight: weight.heavy, color: colors.text },
  lockedText: { color: colors.textSub },
  subtitle: { fontSize: font.small, fontWeight: weight.bold, color: colors.textSub, textAlign: 'center' },
  badge: { position: 'absolute', top: spacing.sm, right: spacing.sm, borderRadius: radius.pill, paddingHorizontal: spacing.sm, paddingVertical: 2 },
  badgeText: { fontSize: font.tiny, fontWeight: weight.heavy },
});
