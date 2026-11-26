import { ALL_CATEGORIES } from '../data/categories';
import type { Category, CategoryItem } from '../types/api';

/**
 * 학습 카테고리 조회. 화면은 이 파일만 쓴다.
 * 지금은 앱 안 임시 데이터(src/data/categories.ts)를 돌려주고,
 * 백엔드 완성 후 같은 함수 이름으로 GET /categories, GET /categories/{id} 호출로 교체
 * (카테고리·문장 추가/수정은 백엔드에서 관리, 앱 업데이트 없이 반영). frontend-plan.md 6-1 참고.
 */

export async function listCategories(): Promise<Category[]> {
  return ALL_CATEGORIES;
}

export async function getCategory(id: string): Promise<Category | null> {
  return ALL_CATEGORIES.find((c) => c.id === id) ?? null;
}

/** 카테고리에서 아직 연습하지 않은 다음 항목 (after가 있으면 그 뒤부터, 끝까지 가면 처음부터) */
export function nextItem(category: Category, practiced: Set<string>, after?: string): CategoryItem | null {
  const items = category.items;
  const start = after ? items.findIndex((i) => i.id === after) + 1 : 0;
  const ordered = [...items.slice(start), ...items.slice(0, start)];
  return ordered.find((i) => !practiced.has(i.id) && i.id !== after) ?? null;
}
