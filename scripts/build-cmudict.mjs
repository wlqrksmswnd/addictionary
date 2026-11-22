// CMU 발음 사전에서 앱용 데이터(src/data/cmudict.json)를 만든다.
// 실행: npm run build:cmudict  (cmu-pronouncing-dictionary는 devDependency)
// - 알파벳 단어(아포스트로피·하이픈 허용)만, 변형 발음 "word(2)"는 버리고 대표 발음만 남긴다.
import { writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { dictionary } from 'cmu-pronouncing-dictionary';

const out = join(dirname(fileURLToPath(import.meta.url)), '..', 'src', 'data', 'cmudict.json');
const WORD = /^[a-z]+(?:['-][a-z]+)*$/;

const result = {};
for (const [word, phones] of Object.entries(dictionary)) {
  if (!WORD.test(word)) continue; // "word(2)" 같은 변형·기호 단어 제외
  result[word] = phones;
}

mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, JSON.stringify(result));
console.log(`cmudict.json: ${Object.keys(result).length} words`);
