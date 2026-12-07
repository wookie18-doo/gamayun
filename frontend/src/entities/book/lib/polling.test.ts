import { makeBook } from '@/shared/testing';
import { booksRefetchInterval } from './polling';

describe('booksRefetchInterval', () => {
  it('polls books whose pages are not created yet', () => {
    expect(booksRefetchInterval([makeBook({ status: 'uploaded', pages_count: 0 })])).toBe(5000);
    expect(booksRefetchInterval([makeBook({ status: 'importing', pages_count: 0 })])).toBe(5000);
  });

  it('does not poll a book that only waits for review', () => {
    expect(booksRefetchInterval([makeBook({ status: 'importing', pages_count: 12 })])).toBe(false);
    expect(booksRefetchInterval([makeBook({ status: 'ready' })])).toBe(false);
  });
});
