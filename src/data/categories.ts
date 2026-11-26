import type { Category, CategoryIcon, CategoryItem, SoundPairId } from '../types/api';

/**
 * 학습 카테고리 — **임시 데이터**.
 * 화면은 이 파일을 직접 읽지 않고 src/api/categories.ts를 거친다.
 * 백엔드 완성 후에는 서버(GET /categories)가 관리하고, 이 id들을 서버 시드 데이터에 그대로 쓴다.
 * 문장은 직접 작성한 초안 (팀 검토 필요). 모든 단어는 CMU 발음 사전에 있음 (scripts/check-categories.mjs).
 */

const toItems = (prefix: string, words: string[], sentences: string[]): CategoryItem[] => [
  ...words.map((text, i) => ({ id: `${prefix}-w${i + 1}`, type: 'word' as const, text })),
  ...sentences.map((text, i) => ({ id: `${prefix}-s${i + 1}`, type: 'sentence' as const, text })),
];

const sound = (id: string, s: SoundPairId, title: string, description: string, words: string[], sentences: string[]): Category => ({
  id,
  kind: 'sound',
  sound: s,
  title,
  description,
  items: toItems(id, words, sentences),
});

const situation = (id: string, icon: CategoryIcon, title: string, description: string, sentences: string[]): Category => ({
  id,
  kind: 'situation',
  icon,
  title,
  description,
  items: toItems(id, [], sentences),
});

export const SOUND_CATEGORIES: Category[] = [
  sound('th', 'TH', 'TH 소리', '혀끝을 윗니에 살짝 대고 — think, they', ['think', 'thank', 'mouth', 'they'], [
    'I think three of them are thirsty.',
    'Thank you for the birthday gift.',
    'They thought about it together.',
    'This is the third thing on the path.',
    'My mother and father are both healthy.',
    'Breathe in through your mouth.',
  ]),
  sound('rl', 'R_L', 'R / L 소리', '혀를 말지, 윗잇몸에 댈지 — right, light', ['right', 'light', 'rice', 'glass'], [
    'The red light is on the right.',
    'Please read the long list slowly.',
    'I really like rice and lemons.',
    'The little girl ran really fast.',
    'Please collect the correct letters.',
    'We rode along the road by the lake.',
  ]),
  sound('fp', 'F_P', 'F / P 소리', '윗니로 아랫입술을 — fan, pan', ['fan', 'fine', 'coffee', 'leaf'], [
    'Five people drank coffee at the party.',
    'Please fill the cup with fresh water.',
    'My father found a perfect place.',
    'I prefer fresh fruit for breakfast.',
    'The fan is next to the pan.',
    'Please put the phone in your pocket.',
  ]),
  sound('vb', 'V_B', 'V / B 소리', '입술을 붙이지 말고 떨리게 — very, berry', ['very', 'vote', 'van', 'vest'], [
    'Very big boats arrive every evening.',
    'I love the blue van and the vest.',
    'I have a very busy November.',
    'Victor drove the van to the beach.',
    'Bring a bag for the vegetables.',
    'We visited a beautiful village.',
  ]),
  sound('ls', 'LONG_SHORT', '장단모음', '길게 vs 짧게 — sheep, ship', ['sheep', 'ship', 'feet', 'fit'], [
    'The sheep is on the ship.',
    'Please sit in this seat.',
    'Did you eat the cheap chips?',
    'Keep your feet in the pool.',
    'The pool is full of people.',
    'We need to sleep a little.',
  ]),
  sound('fc', 'FINAL_CONSONANT', '끝 자음', '마지막 소리를 빠뜨리지 않게 — seat, sea', ['seat', 'beef', 'note', 'wait'], [
    'Take a seat and wait a bit.',
    'I eat beef at night.',
    'Write a short note to the cook.',
    'The cat sat on the big bed.',
    'I need a hot drink and a good book.',
    'Lock the back door at night.',
  ]),
];

export const SITUATION_CATEGORIES: Category[] = [
  situation('intro', 'user', '자기소개', '처음 만난 사람에게 나를 소개해요', [
    "Hi, it's really nice to meet you.",
    'I live in Seoul with my family.',
    'I work at a small travel company.',
    'In my free time, I like reading and playing tennis.',
    'I have a younger brother and a little sister.',
    'I am learning English to travel more.',
    'My favorite food is fried rice.',
    'I think we will be good friends.',
  ]),
  situation('cafe', 'cup', '카페·식당', '주문하고 계산할 때', [
    'Can I get a large coffee, please?',
    'I would like a table for three.',
    'Could I see the menu, please?',
    'I will have the beef and a glass of water.',
    'Can I have it without ice?',
    'Is this seat free?',
    'The food was really good, thank you.',
    'Could we have the bill, please?',
  ]),
  situation('travel', 'plane', '공항·여행', '체크인부터 호텔까지', [
    'Here is my passport and ticket.',
    'I would like a window seat, please.',
    'Where is the baggage claim?',
    'My flight leaves at five thirty.',
    'How far is the hotel from here?',
    'I am here for a business trip.',
    'Could you call a taxi for me?',
    'Is there a free shuttle to the city?',
  ]),
  situation('work', 'briefcase', '면접·회사', '면접 답변과 회사 대화', [
    'Thank you for having me today.',
    'I have three years of experience in marketing.',
    'I really love working with people.',
    'My biggest strength is solving problems.',
    'I can finish the report by Friday.',
    'Let me check my schedule first.',
    'Could you please repeat that slowly?',
    'I look forward to working with you.',
  ]),
  situation('daily', 'chat', '일상 대화', '친구·동료와 가볍게', [
    'What did you do last weekend?',
    'The weather is really nice today.',
    'I feel a little tired this evening.',
    "Let's grab lunch together.",
    'I will be there in five minutes.',
    'Thanks for your help yesterday.',
    'Do you have any plans for the holiday?',
    'Please call me when you arrive.',
  ]),
];

export const ALL_CATEGORIES: Category[] = [...SOUND_CATEGORIES, ...SITUATION_CATEGORIES];
