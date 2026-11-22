import { NavigationContainer } from '@react-navigation/native';
import { createNativeStackNavigator, type NativeStackScreenProps } from '@react-navigation/native-stack';
import { createBottomTabNavigator, type BottomTabScreenProps } from '@react-navigation/bottom-tabs';
import { TabIcon } from '../components/TabIcon';
import { StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors, radius } from '../constants/theme';
import { AddItemScreen } from '../screens/AddItemScreen';
import { HomeScreen } from '../screens/HomeScreen';
import { MyListScreen } from '../screens/MyListScreen';
import { PlaceholderScreen } from '../screens/PlaceholderScreen';
import type { MainTabParamList, RootStackParamList } from './types';

const Stack = createNativeStackNavigator<RootStackParamList>();
const Tab = createBottomTabNavigator<MainTabParamList>();

const TAB_LABELS: Record<keyof MainTabParamList, string> = {
  Home: '홈',
  Library: '내 문장',
  Game: '게임',
  History: '기록',
};

function GameScreen({ route }: BottomTabScreenProps<MainTabParamList, 'Game'>) {
  const pair = route.params?.pair;
  return <PlaceholderScreen title="발음 맞추기 게임" detail={pair ? `선택한 소리: ${pair}` : undefined} />;
}

function HistoryScreen() {
  return <PlaceholderScreen title="학습 기록" />;
}

function PracticeScreen({ route }: NativeStackScreenProps<RootStackParamList, 'Practice'>) {
  return <PlaceholderScreen title="발음 검사" detail={route.params?.text} />;
}

function MainTabs() {
  const insets = useSafeAreaInsets();
  return (
    <Tab.Navigator
      screenOptions={({ route }) => ({
        title: TAB_LABELS[route.name],
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.textSub,
        tabBarIcon: ({ color, focused }) => (
          <View style={[styles.tabIcon, focused && styles.tabIconActive]}>
            <TabIcon name={route.name} color={color} size={26} />
          </View>
        ),
        tabBarLabelStyle: styles.tabLabel,
        tabBarStyle: [styles.tabBar, { height: 66 + insets.bottom, paddingBottom: insets.bottom + 6 }],
        headerTitleStyle: { fontWeight: '800' },
        headerShadowVisible: false,
        headerStyle: styles.header,
      })}
    >
      <Tab.Screen name="Home" component={HomeScreen} options={{ headerShown: false }} />
      <Tab.Screen name="Library" component={MyListScreen} />
      <Tab.Screen name="Game" component={GameScreen} />
      <Tab.Screen name="History" component={HistoryScreen} />
    </Tab.Navigator>
  );
}

export function RootNavigator() {
  return (
    <NavigationContainer>
      <Stack.Navigator>
        <Stack.Screen name="MainTabs" component={MainTabs} options={{ headerShown: false }} />
        <Stack.Screen name="Practice" component={PracticeScreen} options={{ title: '발음 검사' }} />
        <Stack.Screen
          name="AddItem"
          component={AddItemScreen}
          options={{ title: '단어·문장 추가', presentation: 'modal', headerTitleStyle: { fontWeight: '800' } }}
        />
      </Stack.Navigator>
    </NavigationContainer>
  );
}

const styles = StyleSheet.create({
  tabBar: { borderTopWidth: 2, borderTopColor: colors.border, backgroundColor: colors.background, paddingTop: 6 },
  tabLabel: { fontSize: 11, fontWeight: '800', marginTop: 2 },
  tabIcon: { width: 48, height: 30, alignItems: 'center', justifyContent: 'center', borderRadius: radius.chip },
  tabIconActive: { backgroundColor: colors.primarySoft },
  header: { backgroundColor: colors.background },
});
