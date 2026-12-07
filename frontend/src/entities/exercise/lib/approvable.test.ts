import { makeExercise } from '@/shared/testing';
import { splitApprovable } from './approvable';

describe('splitApprovable', () => {
  it('keeps candidates with an answer and counts those that need one', () => {
    const items = [
      makeExercise({ id: 'a', status: 'candidate' }),
      makeExercise({ id: 'b', status: 'candidate', needs_answer: true }),
      makeExercise({ id: 'c', status: 'approved' }),
    ];
    const { ids, skipped } = splitApprovable(items);
    expect(ids).toEqual(['a']);
    expect(skipped).toBe(1);
  });
});
