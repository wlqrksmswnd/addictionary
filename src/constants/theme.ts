/**
 * addictionary 디자인 토큰 (docs/design-plan.md 2장)
 * - 각 색은 face(기본) / Dark(입체 버튼·카드 아래 테두리) / Soft(옅은 배경) 3단계
 * - 그림자 대신 아래 테두리로 입체감 → Android·웹에서 똑같이 보임
 */
export const colors = {
  background: '#FFFFFF',
  surface: '#FFFFFF',
  surfaceAlt: '#F5F6FA',

  // 브랜드 (제안값, 미정)
  primary: '#5B5BF0',
  primaryDark: '#4040C8',
  primarySoft: '#EEEEFF',

  // 보조: 노랑 = 연속 학습·보상, 하늘 = 듣기·게임
  yellow: '#FFC233',
  yellowDark: '#E0A200',
  yellowSoft: '#FFF6DC',
  sky: '#3FB6F2',
  skyDark: '#1E95D0',
  skySoft: '#E5F5FD',

  text: '#26293B',
  textSub: '#777B90',
  textOnColor: '#FFFFFF',
  border: '#E3E5EE',
  borderDark: '#CDD0DD',
  disabled: '#E5E5E5',
  disabledDark: '#C8C8C8',
  disabledText: '#A5A5A5',

  // 점수 3단계 (80↑ / 50~79 / 50↓)
  good: '#3CC36B',
  goodDark: '#2EA057',
  goodSoft: '#E6F8EC',
  goodText: '#1E8A47',
  fair: '#FF9F1C',
  fairDark: '#DB8000',
  fairSoft: '#FFF2DE',
  fairText: '#B36200',
  poor: '#FF5A5F',
  poorDark: '#DB3D42',
  poorSoft: '#FFE9EA',
  poorText: '#D03238',
};

export const spacing = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 };

export const radius = { chip: 12, card: 16, button: 16, pill: 999 };

export const font = { caption: 12, small: 13, body: 15, title: 18, h2: 22, h1: 28, display: 40 };

export const weight = { regular: '400', bold: '700', heavy: '800' } as const;

/** 입체 카드 테두리 (2px + 아래 4px) */
export const cardBorder = {
  borderWidth: 2,
  borderBottomWidth: 4,
  borderColor: colors.border,
};

/** 입체 효과 깊이(px) — 눌리면 이만큼 내려앉음 */
export const DEPTH = 4;

export type ScoreLevel = 'good' | 'fair' | 'poor';

export function scoreLevel(score: number): ScoreLevel {
  if (score >= 80) return 'good';
  if (score >= 50) return 'fair';
  return 'poor';
}

/** fg: 막대·점 / dark: 입체 테두리 / bg: 옅은 배경 / text: 흰 배경 위 글자(대비 확보) */
export function scoreColors(score: number) {
  const level = scoreLevel(score);
  return {
    fg: colors[level],
    dark: colors[`${level}Dark`],
    bg: colors[`${level}Soft`],
    text: colors[`${level}Text`],
  };
}
