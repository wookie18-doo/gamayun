import { availableSubjects, defaultShare, distribute, equalSplit, validatePlan } from './plan-math';

describe('distribute', () => {
  it('uses the largest remainder method and keeps the total', () => {
    expect(distribute(20, [50, 25, 10, 10, 5])).toEqual([10, 5, 2, 2, 1]);
    const parts = distribute(10, [33, 33, 34]);
    expect(parts.reduce((a, b) => a + b, 0)).toBe(10);
  });

  it('returns zeros when nothing is shared', () => {
    expect(distribute(10, [0, 0])).toEqual([0, 0]);
  });
});

describe('validatePlan', () => {
  it('flags subject shares that do not sum to 100', () => {
    const issues = validatePlan([
      { subject_code: 'math', percent: 45 },
      { subject_code: 'spelling', percent: 50 },
    ]);
    expect(issues).toEqual([{ scope: 'subjects', sum: 95 }]);
  });

  it('flags non-empty task type and language lists that miss 100', () => {
    const issues = validatePlan([
      {
        subject_code: 'math', percent: 100,
        task_types: [{ task_type_code: 'numeric', percent: 60 }],
        languages: [{ language: 'ru', percent: 60 }, { language: 'sl', percent: 40 }],
      },
    ]);
    expect(issues).toEqual([{ scope: 'types:math', sum: 60 }]);
  });

  it('accepts a valid plan', () => {
    expect(validatePlan([{ subject_code: 'math', percent: 100 }])).toEqual([]);
  });
});

describe('equalSplit', () => {
  it('sums to exactly 100 for 1..7 subjects, remainder to the first rows', () => {
    for (let count = 1; count <= 7; count += 1) {
      const parts = equalSplit(count);
      expect(parts).toHaveLength(count);
      expect(parts.reduce((a, b) => a + b, 0)).toBe(100);
    }
    expect(equalSplit(3)).toEqual([34, 33, 33]);
    expect(equalSplit(0)).toEqual([]);
  });
});

describe('defaultShare', () => {
  it('gives the first subject 100 and later ones 0 so existing numbers stay', () => {
    expect(defaultShare([], 'math')).toEqual({ subject_code: 'math', percent: 100 });
    expect(defaultShare([{ subject_code: 'math', percent: 100 }], 'spelling')).toEqual({ subject_code: 'spelling', percent: 0 });
  });
});

describe('availableSubjects', () => {
  it('excludes subjects already in the plan', () => {
    const catalog = [{ code: 'math' }, { code: 'spelling' }] as never;
    expect(availableSubjects(catalog, [{ subject_code: 'math', percent: 100 }]).map((item) => item.code)).toEqual(['spelling']);
  });
});
