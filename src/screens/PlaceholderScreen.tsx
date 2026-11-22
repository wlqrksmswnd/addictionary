import { StyleSheet, Text, View } from 'react-native';
import { colors, font, spacing } from '../constants/theme';

type Props = { title: string; detail?: string };

/** 아직 구현 전인 화면 */
export function PlaceholderScreen({ title, detail }: Props) {
  return (
    <View style={styles.container}>
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.sub}>준비 중인 화면이에요.</Text>
      {detail ? <Text style={styles.detail}>{detail}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: spacing.xl, backgroundColor: colors.background },
  title: { fontSize: font.h2, fontWeight: '700', color: colors.text },
  sub: { marginTop: spacing.sm, fontSize: font.body, color: colors.textSub },
  detail: { marginTop: spacing.md, fontSize: font.body, color: colors.primary, textAlign: 'center' },
});
