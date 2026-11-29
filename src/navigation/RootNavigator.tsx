import { NavigationContainer } from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { TabIcon } from '../components/TabIcon';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';
import { AppTopBar } from '../components/AppTopBar';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors, font, radius, weight } from '../constants/theme';
import { useAuth } from '../auth/AuthProvider';
import { AddItemScreen } from '../screens/AddItemScreen';
import { DesignPreviewScreen, LessonDemoScreen } from '../screens/DesignPreviewScreen';
import { CategoryScreen } from '../screens/CategoryScreen';
import { HomeScreen } from '../screens/HomeScreen';
import { LibraryScreen } from '../screens/LibraryScreen';
import { LoginScreen } from '../screens/LoginScreen';
import { MyListScreen } from '../screens/MyListScreen';
import { GameHomeScreen } from '../screens/GameHomeScreen';
import { GameListenScreen } from '../screens/GameListenScreen';
import { GameSpeakScreen } from '../screens/GameSpeakScreen';
import { HistoryScreen } from '../screens/HistoryScreen';
import { PracticeScreen } from '../screens/PracticeScreen';
import { ResultScreen } from '../screens/ResultScreen';
import { SessionDetailScreen } from '../screens/SessionDetailScreen';
import { SettingsScreen } from '../screens/SettingsScreen';
import type { MainTabParamList, RootStackParamList } from './types';

const Stack = createNativeStackNavigator<RootStackParamList>();

/** 탭·스택 공통 헤더: 흰 배경 + 아래 2px 선, 굵은 제목, 진한 뒤로가기 */
const HEADER_OPTIONS = {
  headerTitleStyle: { fontSize: font.title, fontWeight: weight.heavy, color: colors.text },
  headerTintColor: colors.text,
  headerShadowVisible: false,
  headerBackground: () => <View style={styles.headerBg} />,
} as const;

const Tab = createBottomTabNavigator<MainTabParamList>();

const TAB_LABELS: Record<keyof MainTabParamList, string> = {
  Home: '홈',
  Library: '학습',
  Game: '게임',
  History: '기록',
};

function MainTabs() {
  const insets = useSafeAreaInsets();
  return (
    <Tab.Navigator
      screenOptions={({ route }) => ({
        title: TAB_LABELS[route.name],
        tabBarActiveTintColor: colors.primaryText,
        tabBarInactiveTintColor: colors.textSub,
        tabBarIcon: ({ color, focused }) => (
          <View style={[styles.tabIcon, focused && styles.tabIconActive]}>
            <TabIcon name={route.name} color={color} size={26} />
          </View>
        ),
        tabBarLabelStyle: styles.tabLabel,
        tabBarStyle: [styles.tabBar, { height: 66 + insets.bottom, paddingBottom: insets.bottom + 6 }],
        // 네 탭 공통 상단 바 — 제목은 탭 이름과 같게, 홈은 로고
        header: () => <AppTopBar title={route.name === 'Home' ? undefined : TAB_LABELS[route.name]} />,
      })}
    >
      <Tab.Screen name="Home" component={HomeScreen} />
      <Tab.Screen name="Library" component={LibraryScreen} />
      <Tab.Screen name="Game" component={GameHomeScreen} />
      <Tab.Screen name="History" component={HistoryScreen} />
    </Tab.Navigator>
  );
}

/** 로그인 여부에 따라 화면 묶음을 바꿈 (로그인 전: 로그인 화면만 / 로그인 후: 앱 화면) */
export function RootNavigator() {
  const { status } = useAuth();

  if (status === 'loading') {
    return (
      <View style={styles.splash}>
        <ActivityIndicator color={colors.primary} size="large" />
      </View>
    );
  }

  return (
    <NavigationContainer>
      <Stack.Navigator screenOptions={{ ...HEADER_OPTIONS, headerBackButtonDisplayMode: 'minimal' }}>
        {status === 'signedOut' ? (
          <Stack.Screen name="Login" component={LoginScreen} options={{ headerShown: false, title: '로그인' }} />
        ) : (
          <>
            <Stack.Screen name="MainTabs" component={MainTabs} options={{ headerShown: false }} />
            <Stack.Screen name="Practice" component={PracticeScreen} options={{ title: '발음 검사' }} />
            <Stack.Screen name="Category" component={CategoryScreen} options={{ title: '카테고리' }} />
            <Stack.Screen name="MyList" component={MyListScreen} options={{ title: '내 문장' }} />
            <Stack.Screen name="Result" component={ResultScreen} options={{ title: '발음 검사 결과' }} />
            <Stack.Screen name="SessionDetail" component={SessionDetailScreen} options={{ title: '지난 발음 검사' }} />
            <Stack.Screen name="GameListen" component={GameListenScreen} options={{ headerShown: false, title: '듣고 고르기' }} />
            <Stack.Screen name="GameSpeak" component={GameSpeakScreen} options={{ headerShown: false, title: '말하고 맞히기' }} />
            <Stack.Screen
              name="AddItem"
              component={AddItemScreen}
              options={({ navigation }) => ({
                title: '단어·문장 추가',
                presentation: 'modal',
                // 모달임이 분명하게 글자 "닫기"
                headerRight: () => (
                  <Pressable accessibilityRole="button" onPress={() => navigation.goBack()} hitSlop={8} style={({ pressed }) => pressed && styles.pressed}>
                    <Text style={styles.closeText}>닫기</Text>
                  </Pressable>
                ),
              })}
            />
            <Stack.Screen name="Settings" component={SettingsScreen} options={{ title: '설정' }} />
            {__DEV__ ? (
              <>
                <Stack.Screen name="DesignPreview" component={DesignPreviewScreen} options={{ title: '컴포넌트 미리보기' }} />
                <Stack.Screen name="LessonDemo" component={LessonDemoScreen} options={{ headerShown: false, title: '레슨 데모' }} />
              </>
            ) : null}
          </>
        )}
      </Stack.Navigator>
    </NavigationContainer>
  );
}

const styles = StyleSheet.create({
  tabBar: { borderTopWidth: 2, borderTopColor: colors.border, backgroundColor: colors.background, paddingTop: 6 },
  tabLabel: { fontSize: font.tiny, fontWeight: weight.heavy, marginTop: 2 },
  tabIcon: { width: 48, height: 30, alignItems: 'center', justifyContent: 'center', borderRadius: radius.chip },
  tabIconActive: { backgroundColor: colors.track },
  headerBg: { flex: 1, backgroundColor: colors.background, borderBottomWidth: 2, borderBottomColor: colors.border },
  pressed: { opacity: 0.6 },
  closeText: { fontSize: font.body + 1, fontWeight: weight.heavy, color: colors.primaryText, paddingHorizontal: 4 },
  splash: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.background },
});
