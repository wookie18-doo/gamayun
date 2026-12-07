import type { Schema } from '@/shared/api';

// An importing book with pages awaits review, not recognition: no polling
export function booksRefetchInterval(books: Schema<'BookRead'>[] | undefined): number | false {
  const busy = books?.some((book) => (book.status === 'uploaded' || book.status === 'importing') && book.pages_count === 0);
  return busy ? 5000 : false;
}
