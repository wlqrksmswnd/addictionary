import { Pressable, StyleSheet, Text, View, type StyleProp, type ViewStyle } from 'react-native';
import { colors, DEPTH, enFont, font, radius, spacing, weight } from '../../constants/theme';
import { tapHaptic } from '../../utils/haptics';
import { Icon } from './Icon';

export type ChoiceState = 'idle' | 'selected' | 'correct' | 'wrong' | 'dimmed';

type Props = {
  /** 영어 단어 (예: ship) */
  label: string;
  /** 아래 작은 글씨 (발음기호 등) */
  sub?: string;
  state?: ChoiceState;
  onPress?: () => void;
  style?: StyleProp<ViewStyle>;
};

const STYLES: Record<ChoiceState, { face: string; border: string; edge: string; text: string }> = {
  idle: { face: colors.surface, border: colors.border, edge: colors.borderDark, text: colors.text },
  selected: { face: colors.accentSoft, border: colors.accent, edge: colors.accentDark, text: colors.accentDark },
  correct: { face: colors.goodSoft, border: colors.good, edge: colors.goodDark, text: colors.goodText },
  wrong: { face: colors.poorSoft, border: colors.poor, edge: colors.poorDark, text: colors.poorText },
  dimmed: { face: colors.surface, border: colors.border, edge: colors.border, text: colors.disabledText },
};

/** 큰 2지선다 카드 버튼 (ship / sheep). 채점 후 correct/wrong 색 + 아이콘 */
export function ChoiceButton({ label, sub, state = 'idle', onPress, style }: Props) {
  const c = STYLES[state];
  const locked = state === 'correct' || state === 'wrong' || state === 'dimmed';
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ selected: state === 'selected', disabled: locked }}
      disabled={locked || !onPress}
      onPressIn={tapHaptic}
      onPress={onPress}
      style={style}
    >
      {({ pressed }) => (
        <View
          style={[
            styles.face,
            {
              backgroundColor: c.face,
              borderColor: c.border,
              borderBottomColor: c.edge,
              borderBottomWidth: pressed ? 2 : DEPTH + 2,
              marginTop: pressed ? DEPTH : 0,
            },
          ]}
        >
          {state === 'correct' || state === 'wrong' ? (
            <View style={[styles.badge, { backgroundColor: c.border }]}>
              <Icon name={state === 'correct' ? 'check' : 'close'} size={16} color={colors.textOnColor} />
            </View>
          ) : null}
          <Text style={[styles.label, { color: c.text }]} numberOfLines={1} adjustsFontSizeToFit>
            {label}
          </Text>
          {sub ? <Text style={[styles.sub, state !== 'idle' && { color: c.text }]}>{sub}</Text> : null}
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  face: {
    minHeight: 120,
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.xs,
    borderWidth: 2,
    borderRadius: radius.card,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.lg,
  },
  label: { fontSize: font.h1, fontFamily: enFont.black },
  sub: { fontSize: font.body, fontWeight: weight.bold, color: colors.textSub },
  badge: {
    position: 'absolute',
    top: spacing.sm,
    right: spacing.sm,
    width: 26,
    height: 26,
    borderRadius: 13,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
