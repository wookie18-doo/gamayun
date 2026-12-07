import { makeAssignment, makeExercise } from '@/shared/testing';
import { groupBySubject } from './summary';

describe('groupBySubject', () => {
  it('groups by subject in canonical order and counts carried and languages', () => {
    const groups = groupBySubject([
      makeAssignment({ id: '1', position: 1, exercise: makeExercise({ subject_code: 'spelling' }), subject_code: 'spelling' }),
      makeAssignment({ id: '2', position: 2, carried: true }),
      makeAssignment({ id: '3', position: 3, exercise: makeExercise({ language: 'sl' }) }),
    ]);
    expect(groups.map((g) => g.code)).toEqual(['math', 'spelling']);
    expect(groups[0]).toMatchObject({ carried: 1, languages: { ru: 1, sl: 1 } });
    expect(groups[0].items.map((i) => i.id)).toEqual(['2', '3']);
  });

  it('puts unknown subjects last', () => {
    const groups = groupBySubject([makeAssignment({ subject_code: 'chess' }), makeAssignment({ id: '2', position: 2 })]);
    expect(groups.map((g) => g.code)).toEqual(['math', 'chess']);
  });
});
