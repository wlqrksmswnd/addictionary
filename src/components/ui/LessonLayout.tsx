import type { ReactNode } from 'react';
import { Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors, spacing } from '../../constants/theme';
import { Icon } from './Icon';
import { ProgressBar } from './ProgressBar';

type Props = {
  /** 0~1 진행률 */
  progress: number;
  onClose: () => void;
  /** 진행 바 오른쪽 (하트·콤보 StatPill 등) */
  right?: ReactNode;
  children: ReactNode;
  /** 화면 맨 아래 고정 영역 (확인·채점 버튼) */
  footer?: ReactNode;
  /** 본문 스크롤 여부 (기본 true) */
  scroll?: boolean;
};

/**
 * 문제 화면 공통 틀 (발음 검사, 게임): 위 X + 진행 바, 가운데 본문, 아래 고정 버튼.
 * 헤더 없이(headerShown: false) 쓰는 화면용이라 안전 영역을 직접 처리한다.
 */
export function LessonLayout({ progress, onClose, right, children, footer, scroll = true }: Props) {
  const insets = useSafeAreaInsets();
  const Body = scroll ? ScrollView : View;
  return (
    <View style={[styles.screen, { paddingTop: insets.top + spacing.sm }]}>
      <View style={styles.top}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="닫기"
          hitSlop={10}
          onPress={onClose}
          style={({ pressed }) => [styles.close, pressed && styles.pressed]}
        >
          <Icon name="close" size={24} color={colors.textSub} />
        </Pressable>
        <View style={styles.bar}>
          <ProgressBar value={progress} height={16} />
        </View>
        {right}
      </View>

      <Body style={styles.body} contentContainerStyle={scroll ? styles.bodyContent : undefined}>
        {children}
      </Body>

      {footer ? <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.lg }]}>{footer}</View> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  top: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingHorizontal: spacing.lg, paddingBottom: spacing.sm },
  close: { padding: spacing.xs },
  pressed: { opacity: 0.6 },
  bar: { flex: 1 },
  body: { flex: 1 },
  bodyContent: { flexGrow: 1, padding: spacing.lg },
  footer: { paddingHorizontal: spacing.lg, paddingTop: spacing.lg, borderTopWidth: 2, borderTopColor: colors.border },
});
