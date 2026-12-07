import type { Schema } from '@/shared/api';

type SubjectShare = Schema<'SubjectShareDTO'>;

export interface PlanIssue {
  scope: string;
  sum: number;
}

export function distribute(total: number, percents: number[]): number[] {
  const sum = percents.reduce((acc, value) => acc + value, 0);
  if (sum <= 0) {
    return percents.map(() => 0);
  }
  const exact = percents.map((value) => (total * value) / sum);
  const result = exact.map(Math.floor);
  let left = total - result.reduce((acc, value) => acc + value, 0);
  const order = exact
    .map((value, index) => ({ index, rest: value - Math.floor(value) }))
    .sort((a, b) => b.rest - a.rest || a.index - b.index);
  for (const item of order) {
    if (left <= 0) {
      break;
    }
    result[item.index] += 1;
    left -= 1;
  }
  return result;
}

export function validatePlan(subjects: SubjectShare[]): PlanIssue[] {
  const issues: PlanIssue[] = [];
  const total = subjects.reduce((acc, item) => acc + item.percent, 0);
  if (total !== 100) {
    issues.push({ scope: 'subjects', sum: total });
  }
  subjects.forEach((subject) => {
    const types = subject.task_types ?? [];
    const typesSum = types.reduce((acc, item) => acc + item.percent, 0);
    if (types.length > 0 && typesSum !== 100) {
      issues.push({ scope: `types:${subject.subject_code}`, sum: typesSum });
    }
    const languages = subject.languages ?? [];
    const languagesSum = languages.reduce((acc, item) => acc + item.percent, 0);
    if (languages.length > 0 && languagesSum !== 100) {
      issues.push({ scope: `languages:${subject.subject_code}`, sum: languagesSum });
    }
  });
  return issues;
}

export function equalSplit(count: number): number[] {
  return distribute(100, Array.from({ length: count }, () => 1));
}

export function defaultShare(subjects: SubjectShare[], code: string): SubjectShare {
  return { subject_code: code, percent: subjects.length === 0 ? 100 : 0 };
}

export function availableSubjects(catalog: Schema<'SubjectRead'>[], subjects: SubjectShare[]): Schema<'SubjectRead'>[] {
  const used = new Set(subjects.map((item) => item.subject_code));
  return catalog.filter((item) => !used.has(item.code));
}
