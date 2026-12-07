import type { Schema } from '@/shared/api';

export function splitApprovable(exercises: Schema<'ExerciseRead'>[]): ApprovableSplit {
  const candidates = exercises.filter((item) => item.status === 'candidate');
  const ready = candidates.filter((item) => !item.needs_answer);
  return { ids: ready.map((item) => item.id), skipped: candidates.length - ready.length };
}

export interface ApprovableSplit {
  ids: string[];
  skipped: number;
}
