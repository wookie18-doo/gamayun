import type { Schema } from '@/shared/api';

type Json = Record<string, unknown>;

export type MathType = 'numeric' | 'expression' | 'combinatorics' | 'logic' | 'geometry';
export type AnswerIssue = 'number' | 'integer';

export const RETYPABLE_TYPES: MathType[] = ['numeric', 'expression', 'combinatorics', 'logic', 'geometry'];

export const EMPTY_ANSWER_INPUT: AnswerInput = { value: '', unit: '', text: '', multiple: false };

const NUMBER = /^(-?\d+(?:[.,]\d+)?)(?:\/(\d+))?$/;

export function isRetypable(exercise: Schema<'ExerciseRead'>): boolean {
  return (exercise.status === 'candidate' || exercise.status === 'rejected') && exercise.subject_code === 'math' && isMathType(exercise.task_type_code);
}

export function isMathType(code: string): code is MathType {
  return (RETYPABLE_TYPES as string[]).includes(code);
}

export function bodyKeyOf(type: MathType): 'question' | 'expression' {
  return type === 'expression' ? 'expression' : 'question';
}

export function rekeyBody(type: MathType, text: string): Json {
  return { [bodyKeyOf(type)]: text };
}

export function supportsMultiple(type: MathType): boolean {
  return type !== 'numeric' && type !== 'expression';
}

export function buildAnswer(type: MathType, input: AnswerInput): Json | null {
  if (type === 'logic') {
    if (input.multiple) {
      const items = lines(input.text);
      return items.length > 0 ? { items } : null;
    }
    return input.text.trim() ? { text: input.text.trim() } : null;
  }
  const unit = input.unit.trim();
  const withUnit = (answer: Json): Json => (type === 'geometry' && unit ? { ...answer, unit } : answer);
  if (input.multiple && supportsMultiple(type)) {
    const items = lines(input.text);
    if (items.length === 0) {
      return null;
    }
    return withUnit({ items: type === 'combinatorics' ? items.map(Number) : items });
  }
  const value = input.value.trim();
  return value ? withUnit({ value }) : null;
}

export function validateAnswer(type: MathType, input: AnswerInput): AnswerIssue | null {
  if (type === 'logic' || type === 'expression') {
    return null;
  }
  const values = input.multiple && supportsMultiple(type) ? lines(input.text) : [input.value.trim()].filter(Boolean);
  const check = type === 'combinatorics' ? (value: string) => (/^\d+$/.test(value) ? null : 'integer') : (value: string) => (isNumber(value) ? null : 'number');
  for (const value of values) {
    const issue = check(value);
    if (issue) {
      return issue;
    }
  }
  return null;
}

export function answerInputFrom(type: MathType, stored: Json | null | undefined): AnswerPrefill {
  const rest: Json = { ...(stored ?? {}) };
  delete rest.needs_answer;
  const keys = Object.keys(rest);
  if (keys.length === 0) {
    return { input: { ...EMPTY_ANSWER_INPUT }, dropped: false };
  }
  if (type === 'logic') {
    if (keys.length === 1 && typeof rest.text === 'string') {
      return { input: { ...EMPTY_ANSWER_INPUT, text: rest.text }, dropped: false };
    }
    if (keys.length === 1 && Array.isArray(rest.items)) {
      return { input: { ...EMPTY_ANSWER_INPUT, multiple: true, text: rest.items.map(String).join('\n') }, dropped: false };
    }
  } else {
    const unitOk = (key: string) => key === 'unit' && type === 'geometry';
    const unit = typeof rest.unit === 'string' ? rest.unit : '';
    if (isScalar(rest.value) && keys.every((key) => key === 'value' || unitOk(key))) {
      return { input: { ...EMPTY_ANSWER_INPUT, value: String(rest.value), unit }, dropped: false };
    }
    if (supportsMultiple(type) && Array.isArray(rest.items) && keys.every((key) => key === 'items' || unitOk(key))) {
      return { input: { ...EMPTY_ANSWER_INPUT, multiple: true, text: rest.items.map(String).join('\n'), unit }, dropped: false };
    }
  }
  return { input: { ...EMPTY_ANSWER_INPUT }, dropped: true };
}

export interface AnswerInput {
  value: string;
  unit: string;
  text: string;
  multiple: boolean;
}

export interface AnswerPrefill {
  input: AnswerInput;
  dropped: boolean;
}

function lines(text: string): string[] {
  return text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);
}

function isScalar(value: unknown): value is string | number {
  return typeof value === 'string' || typeof value === 'number';
}

function isNumber(value: string): boolean {
  const match = NUMBER.exec(value);
  if (!match) {
    return false;
  }
  if (match[2] === undefined) {
    return true;
  }
  return !/[.,]/.test(match[1]) && Number(match[2]) !== 0;
}
