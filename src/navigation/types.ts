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
  /** 설정 (홈 상단 톱니바퀴) */
  Settings: undefined;
  /** 개발용 공통 컴포넌트 미리보기 (설정 → __DEV__) */
  DesignPreview: undefined;
  /** 개발용 레슨(게임) 흐름 데모 */
  LessonDemo: undefined;
  /** 로그인/회원가입 — 로그인 전에만 존재 */
  Login: undefined;
};

declare global {
  // eslint-disable-next-line @typescript-eslint/no-namespace
  namespace ReactNavigation {
    interface RootParamList extends RootStackParamList {}
  }
}
