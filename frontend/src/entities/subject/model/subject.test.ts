import { subjectMeta } from '../lib/subject-meta';

describe('subjectMeta', () => {
  it('maps known codes to token classes', () => {
    expect(subjectMeta('math')).toMatchObject({ label: 'Математика', dotClass: 'bg-subject-math' });
    expect(subjectMeta('retelling').dotClass).toBe('bg-subject-retelling');
  });

  it('falls back to a neutral style for unknown codes', () => {
    expect(subjectMeta('chess')).toMatchObject({ label: 'chess', dotClass: 'bg-muted-foreground' });
  });
});
