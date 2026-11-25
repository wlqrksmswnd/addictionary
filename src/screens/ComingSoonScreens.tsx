import { StyleSheet, Text, View } from 'react-native';
import type { BottomTabScreenProps } from '@react-navigation/bottom-tabs';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Card } from '../components/ui/Card';
import { ListenControls } from '../components/ui/ListenControls';
import { SOUND_LABELS } from '../constants/sounds';
import { colors, enFont, font, radius, spacing, weight } from '../constants/theme';
import type { MainTabParamList, RootStackParamList } from '../navigation/types';
import { PlaceholderScreen } from './PlaceholderScreen';

/** 아직 구현 전인 화면들 (모델·게임 데이터가 나오면 실제 화면으로 교체) */

export function GameComingSoon({ route }: BottomTabScreenProps<MainTabParamList, 'Game'>) {
  const pair = route.params?.pair;
  return (
    <PlaceholderScreen
      icon="headphones"
      tone="sky"
      title="발음 맞추기 게임"
      body={'ship 일까, sheep 일까?\n귀로 듣고 고르는 게임이 곧 열려요.'}
    >
      {pair ? (
        <View style={styles.chipRow}>
          <Text style={styles.chipLabel}>선택한 소리</Text>
          <View style={styles.chip}>
            <Text style={styles.chipText}>{SOUND_LABELS[pair]}</Text>
          </View>
        </View>
      ) : null}
    </PlaceholderScreen>
  );
}

export function HistoryComingSoon() {
  return (
    <PlaceholderScreen
      icon="chart"
      tone="yellow"
      title="학습 기록"
      body={'연습할수록 점수 변화와\n약한 소리 순위가 여기에 쌓여요.'}
    />
  );
}

export function PracticeComingSoon({ route }: NativeStackScreenProps<RootStackParamList, 'Practice'>) {
  const text = route.params?.text;
  return (
    <PlaceholderScreen icon="mic" title="발음 검사" body={'AI 채점 기능을 준비하고 있어요.\n먼저 원어민 발음을 들어보세요.'}>
      {text ? (
        <Card style={styles.sentenceCard}>
          <Text style={styles.sentence}>{text}</Text>
          <ListenControls text={text} />
        </Card>
      ) : null}
    </PlaceholderScreen>
  );
}

const styles = StyleSheet.create({
  chipRow: { alignItems: 'center', gap: spacing.sm },
  chipLabel: { fontSize: font.caption, fontWeight: weight.bold, color: colors.textSub },
  chip: {
    backgroundColor: colors.skySoft,
    borderWidth: 2,
    borderColor: colors.sky,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.xs,
  },
  chipText: { fontSize: font.body, fontWeight: weight.heavy, color: colors.skyDark },
  sentenceCard: { alignItems: 'center', gap: spacing.md },
  sentence: { fontSize: font.h2, lineHeight: 30, fontFamily: enFont.heavy, color: colors.text, textAlign: 'center' },
});
