import type { SoundPairId } from '../types/api';
import { SOUND_CATEGORIES } from './categories';

/**
 * 오늘의 추천 문장 (소리별). 약한 소리에 맞춰 홈에서 하나 고른다.
 * 소리별 학습 카테고리의 문장을 그대로 써서, 홈에서 연습해도 카테고리 진행률에 반영된다.
 * 서버 연동 후에는 GET /recommend 로 교체.
 */
function sentencesOf(sound: SoundPairId) {
  const category = SOUND_CATEGORIES.find((c) => c.sound === sound)!;
  return { category, items: category.items.filter((i) => i.type === 'sentence') };
}

/** 날짜마다 다른 문장이 나오도록 (같은 날은 같은 문장) */
export function pickRecommended(sound: SoundPairId, date = new Date()) {
  const { category, items } = sentencesOf(sound);
  const day = Math.floor(date.getTime() / 86_400_000);
  const item = items[day % items.length];
  return { id: item.id, text: item.text, categoryId: category.id };
}
