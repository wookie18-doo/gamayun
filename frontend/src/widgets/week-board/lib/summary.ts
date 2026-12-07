import type { Schema } from '@/shared/api';

type Assignment = Schema<'AssignmentRead'>;

const ORDER = ['math', 'spelling', 'copybook', 'retelling', 'drawing'];

export interface SubjectGroup {
  code: string;
  items: Assignment[];
  carried: number;
  languages: Record<string, number>;
}

export function groupBySubject(assignments: Assignment[]): SubjectGroup[] {
  const groups = new Map<string, SubjectGroup>();
  [...assignments]
    .sort((a, b) => a.position - b.position)
    .forEach((item) => {
      const group = groups.get(item.subject_code) ?? { code: item.subject_code, items: [], carried: 0, languages: {} };
      group.items.push(item);
      group.carried += item.carried ? 1 : 0;
      const language = item.exercise.language;
      group.languages[language] = (group.languages[language] ?? 0) + 1;
      groups.set(item.subject_code, group);
    });
  const rank = (code: string) => (ORDER.includes(code) ? ORDER.indexOf(code) : ORDER.length);
  return [...groups.values()].sort((a, b) => rank(a.code) - rank(b.code));
}
