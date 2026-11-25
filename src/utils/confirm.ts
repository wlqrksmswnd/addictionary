import { Alert, Platform } from 'react-native';

type Options = { title: string; message: string; confirmText?: string; destructive?: boolean };

/** 확인 창 (웹은 window.confirm, 앱은 Alert). 확인하면 true */
export function confirm({ title, message, confirmText = '확인', destructive = false }: Options): Promise<boolean> {
  if (Platform.OS === 'web') return Promise.resolve(window.confirm(`${title}\n\n${message}`));
  return new Promise((resolve) => {
    Alert.alert(title, message, [
      { text: '취소', style: 'cancel', onPress: () => resolve(false) },
      { text: confirmText, style: destructive ? 'destructive' : 'default', onPress: () => resolve(true) },
    ]);
  });
}
