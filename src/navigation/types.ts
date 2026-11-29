import type { NavigatorScreenParams } from '@react-navigation/native';
import type { AssessResult, SoundPairId } from '../types/api';

export type MainTabParamList = {
  Home: undefined;
  Library: undefined;
  Game: { pair?: SoundPairId } | undefined;
  History: undefined;
};

export type RootStackParamList = {
  MainTabs: NavigatorScreenParams<MainTabParamList>;
  /** 발음 검사 — 홈/내 문장 양쪽에서 재사용 */
  Practice: { sentenceId?: string; text?: string; categoryId?: string } | undefined;
  /** 학습 카테고리 상세 (학습 탭 → 카테고리) */
  Category: { categoryId: string };
  /** 2.5 내 문장 목록 (학습 탭 맨 위 카드에서 들어감) */
  MyList: undefined;
  /** 2.5 단어·문장 추가 */
  AddItem: undefined;
  /** 2.6 게임 듣기 모드 (소리 하나 또는 섞어서) */
  GameListen: { sound: SoundPairId | 'MIXED' };
  /** 2.6 게임 말하기 모드 — 단어를 말하면 서버가 어느 쪽으로 들렸는지 판정 */
  GameSpeak: { sound: SoundPairId | 'MIXED' };
  /** 2.3 발음 검사 결과 (서버 채점) */
  Result: { text: string; sentenceId?: string; categoryId?: string; audioUri: string | null; result: AssessResult };
  /** 2.7 기록 상세 — 지난 발음 검사 결과를 읽기 전용으로 */
  SessionDetail: { attemptId: string };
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
