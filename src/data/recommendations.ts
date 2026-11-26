import type { SoundPairId } from '../types/api';

/**
 * 오늘의 추천 문장 (소리별). 약한 소리에 맞춰 홈에서 하나 고른다.
 * 서버 연동 후에는 GET /recommend 로 교체.
 */
export const RECOMMENDED_SENTENCES: Record<SoundPairId, string[]> = {
  TH: ['I think three of them are thirsty.', 'Thank you for the birthday gift.', 'They thought about it together.'],
  R_L: ['The red light is on the right.', 'Please read the long list slowly.', 'I really like rice and lemons.'],
  F_P: ['Five people drank coffee at the party.', 'Please fill the cup with fresh water.', 'My father found a perfect place.'],
  V_B: ['Very big boats arrive every evening.', 'I love the blue van and the vest.', 'Bring your voice to the vote.'],
  LONG_SHORT: ['The sheep is on the ship.', 'Please sit in this seat.', 'I will leave, but you can live here.'],
  FINAL_CONSONANT: ['Take a seat and wait a bit.', 'I eat beef at night.', 'Write a short note to the cook.'],
};

/** 날짜마다 다른 문장이 나오도록 (같은 날은 같은 문장) */
export function pickRecommended(sound: SoundPairId, date = new Date()) {
  const list = RECOMMENDED_SENTENCES[sound];
  const day = Math.floor(date.getTime() / 86_400_000);
  const index = day % list.length;
  return { id: `rec-${sound}-${index}`, text: list[index] };
}
