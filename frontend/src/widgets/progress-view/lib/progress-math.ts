import type { Schema } from '@/shared/api';

export function accuracyPercent(level: Schema<'TopicLevelDTO'>): number | null {
  return level.attempts > 0 ? Math.round((level.correct / level.attempts) * 100) : null;
}

export function sortErrorTopics(topics: Schema<'ErrorTopicDTO'>[]): Schema<'ErrorTopicDTO'>[] {
  return [...topics].sort((a, b) => b.errors - a.errors);
}

export function groupLevels(levels: Schema<'TopicLevelDTO'>[]): Map<string, Schema<'TopicLevelDTO'>[]> {
  const groups = new Map<string, Schema<'TopicLevelDTO'>[]>();
  levels.forEach((level) => groups.set(level.subject_code, [...(groups.get(level.subject_code) ?? []), level]));
  return groups;
}
