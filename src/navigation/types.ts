import type { NavigatorScreenParams } from '@react-navigation/native';
import type { SoundPairId } from '../types/api';

export type MainTabParamList = {
  Home: undefined;
  Library: undefined;
  Game: { pair?: SoundPairId } | undefined;
  History: undefined;
};

export type RootStackParamList = {
  MainTabs: NavigatorScreenParams<MainTabParamList>;
  /** 발음 검사 — 홈/내 문장 양쪽에서 재사용 */
  Practice: { sentenceId?: string; text?: string } | undefined;
  /** 2.5 단어·문장 추가 */
  AddItem: undefined;
};

declare global {
  // eslint-disable-next-line @typescript-eslint/no-namespace
  namespace ReactNavigation {
    interface RootParamList extends RootStackParamList {}
  }
}
