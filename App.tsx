import { useEffect } from 'react';
import { ActivityIndicator, View } from 'react-native';
import { Nunito_700Bold, Nunito_800ExtraBold, Nunito_900Black, useFonts } from '@expo-google-fonts/nunito';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { loadSettings } from './src/api/settings';
import { AuthProvider } from './src/auth/AuthProvider';
import { colors } from './src/constants/theme';
import { RootNavigator } from './src/navigation/RootNavigator';

export default function App() {
  // 영어 글꼴(Nunito). 실패해도 시스템 글꼴로 계속 진행
  const [fontsLoaded, fontError] = useFonts({ Nunito_700Bold, Nunito_800ExtraBold, Nunito_900Black });

  useEffect(() => {
    loadSettings();
  }, []);

  if (!fontsLoaded && !fontError) {
    return (
      <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.background }}>
        <ActivityIndicator color={colors.primary} size="large" />
      </View>
    );
  }

  return (
    <SafeAreaProvider>
      <AuthProvider>
        <RootNavigator />
      </AuthProvider>
      <StatusBar style="dark" />
    </SafeAreaProvider>
  );
}
