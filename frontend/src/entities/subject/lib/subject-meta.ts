export interface SubjectMeta {
  label: string;
  dotClass: string;
  softClass: string;
  textClass: string;
}

const KNOWN: Record<string, SubjectMeta> = {
  math: { label: 'Математика', dotClass: 'bg-subject-math', softClass: 'bg-subject-math-soft', textClass: 'text-subject-math' },
  spelling: { label: 'Правописание', dotClass: 'bg-subject-spelling', softClass: 'bg-subject-spelling-soft', textClass: 'text-subject-spelling' },
  copybook: { label: 'Прописи', dotClass: 'bg-subject-copybook', softClass: 'bg-subject-copybook-soft', textClass: 'text-subject-copybook' },
  retelling: { label: 'Пересказ', dotClass: 'bg-subject-retelling', softClass: 'bg-subject-retelling-soft', textClass: 'text-subject-retelling' },
  drawing: { label: 'Рисование', dotClass: 'bg-subject-drawing', softClass: 'bg-subject-drawing-soft', textClass: 'text-subject-drawing' },
};

export function subjectMeta(code: string): SubjectMeta {
  return (
    KNOWN[code] ?? { label: code, dotClass: 'bg-muted-foreground', softClass: 'bg-subtle', textClass: 'text-muted-foreground' }
  );
}
