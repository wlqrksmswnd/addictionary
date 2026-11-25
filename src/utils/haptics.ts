import { Platform } from 'react-native';
import * as Haptics from 'expo-haptics';
import { getSettings } from '../api/settings';

/** 진동 (설정에서 끄면 안 함, 웹은 없음) */
const enabled = () => Platform.OS !== 'web' && getSettings().haptics;

/** 버튼 누를 때 짧게 */
export function tapHaptic() {
  if (enabled()) Haptics.selectionAsync().catch(() => {});
}

/** 정답/오답 알림 */
export function feedbackHaptic(kind: 'correct' | 'wrong' | 'info') {
  if (!enabled()) return;
  const type =
    kind === 'correct'
      ? Haptics.NotificationFeedbackType.Success
      : kind === 'wrong'
        ? Haptics.NotificationFeedbackType.Error
        : Haptics.NotificationFeedbackType.Warning;
  Haptics.notificationAsync(type).catch(() => {});
}
