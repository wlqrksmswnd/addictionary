// 카테고리 임시 데이터 검사: 모든 단어가 CMU 사전에 있는지, 20단어 이하인지,
// 소리별 카테고리 문장에 그 소리가 들어 있는지. 실행: node scripts/check-categories.mjs
import { readFileSync } from 'node:fs';

const dict = JSON.parse(readFileSync(new URL('../src/data/cmudict.json', import.meta.url), 'utf8'));
const src = readFileSync(new URL('../src/data/categories.ts', import.meta.url), 'utf8');

const SOUND_PHONES = {
  TH: ['TH', 'DH'],
  R_L: ['R', 'L'],
  F_P: ['F', 'P'],
  V_B: ['V', 'B'],
  LONG_SHORT: ['IY', 'IH', 'UW', 'UH'],
};
const VOWELS = new Set(['AA', 'AE', 'AH', 'AO', 'AW', 'AY', 'EH', 'ER', 'EY', 'IH', 'IY', 'OW', 'OY', 'UH', 'UW']);
const phonesOf = (w) => (dict[w] ?? '').split(' ').filter(Boolean).map((p) => p.replace(/\d/, ''));
const hasSound = (words, sound) =>
  words.some((w) => {
    const ph = phonesOf(w);
    if (sound === 'FINAL_CONSONANT') return ph.length > 0 && !VOWELS.has(ph[ph.length - 1]);
    return ph.some((p) => SOUND_PHONES[sound].includes(p));
  });

let errors = 0;
let count = 0;
// sound('id', 'SOUND', ...) 또는 situation('id', ...) 블록 단위로 나눔
const blocks = src.split(/\n  (?=sound\(|situation\()/).slice(1);
const ids = new Set();
for (const block of blocks) {
  const [, kind, id] = block.match(/^(sound|situation)\('([^']+)'/);
  if (ids.has(id)) (errors++, console.log(`중복 id: ${id}`));
  ids.add(id);
  const soundId = kind === 'sound' ? block.match(/^sound\('[^']+', '([A-Z_]+)'/)[1] : null;
  const strings = [...block.matchAll(/(['"])((?:(?!\1).)*[A-Za-z]{2,}(?:(?!\1).)*)\1/g)].map((m) => m[2]).filter((s) => /^[A-Za-z]/.test(s) && !/^[A-Z_]+$/.test(s));
  const texts = strings.slice(0).filter((s) => s !== id && !/[가-힣]/.test(s) && !['user', 'cup', 'plane', 'briefcase', 'chat'].includes(s));
  for (const text of texts) {
    count++;
    const words = text.toLowerCase().split(/\s+/).map((w) => w.replace(/[^a-z'-]/g, '')).filter(Boolean);
    if (words.length > 20) (errors++, console.log(`20단어 초과: ${text}`));
    const missing = words.filter((w) => !dict[w]);
    if (missing.length) (errors++, console.log(`[${id}] 사전에 없음 ${missing.join(', ')}: ${text}`));
    if (soundId && !hasSound(words, soundId)) (errors++, console.log(`[${id}] ${soundId} 소리 없음: ${text}`));
  }
}
console.log(`카테고리 ${ids.size}개, 항목 ${count}개 검사, 문제 ${errors}개`);
process.exit(errors ? 1 : 0);
