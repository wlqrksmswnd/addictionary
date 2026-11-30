/**
 * 개발용 기능(컴포넌트 미리보기, 서버 주소 직접 입력)은 .env에 EXPO_PUBLIC_SHOW_DEV_TOOLS=1일 때만.
 * 시연(Expo Go)은 개발 모드라 __DEV__로는 못 숨김. APK 빌드에는 이 값을 넣지 않는다.
 */
export const SHOW_DEV_TOOLS = process.env.EXPO_PUBLIC_SHOW_DEV_TOOLS === '1';
