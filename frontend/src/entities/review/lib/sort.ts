import type { Schema } from '@/shared/api';

export function sortReviewItems(items: Schema<'ReviewItemRead'>[]): Schema<'ReviewItemRead'>[] {
  return [...items].sort((a, b) => Number(b.needs_attention) - Number(a.needs_attention));
}
