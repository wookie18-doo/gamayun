import { makeExercise } from '@/shared/testing';
import {
  buildAnswer, answerInputFrom, EMPTY_ANSWER_INPUT, isRetypable, rekeyBody, RETYPABLE_TYPES, supportsMultiple, validateAnswer,
} from './exercise-shape';

const input = (over: Partial<typeof EMPTY_ANSWER_INPUT>) => ({ ...EMPTY_ANSWER_INPUT, ...over });

describe('rekeyBody', () => {
  it('moves the condition to the key of the new type and keeps nothing else', () => {
    expect(rekeyBody('logic', 'Условие')).toEqual({ question: 'Условие' });
    expect(rekeyBody('expression', 'Условие')).toEqual({ expression: 'Условие' });
    for (const type of ['numeric', 'combinatorics', 'geometry'] as const) {
      expect(rekeyBody(type, 'x')).toEqual({ question: 'x' });
    }
  });
});

describe('buildAnswer', () => {
  it('builds the exact object per type and returns null for an empty form', () => {
    expect(buildAnswer('numeric', input({ value: ' 92 ' }))).toEqual({ value: '92' });
    expect(buildAnswer('expression', input({ value: '7/12' }))).toEqual({ value: '7/12' });
    expect(buildAnswer('combinatorics', input({ value: '24' }))).toEqual({ value: '24' });
    expect(buildAnswer('geometry', input({ value: '12', unit: 'см' }))).toEqual({ value: '12', unit: 'см' });
    expect(buildAnswer('geometry', input({ value: '12' }))).toEqual({ value: '12' });
    expect(buildAnswer('logic', input({ text: 'да' }))).toEqual({ text: 'да' });
    expect(buildAnswer('logic', input({ multiple: true, text: 'a\n\n b \n' }))).toEqual({ items: ['a', 'b'] });
    expect(buildAnswer('numeric', input({}))).toBeNull();
    expect(buildAnswer('logic', input({ text: '  ' }))).toBeNull();
  });

  it('never carries needs_answer', () => {
    expect(JSON.stringify(buildAnswer('logic', input({ text: 'x' })))).not.toContain('needs_answer');
  });
});

describe('several answers (all must be given)', () => {
  const many = (text: string, over: Partial<typeof EMPTY_ANSWER_INPUT> = {}) => input({ multiple: true, text, ...over });

  it('builds items for combinatorics and geometry', () => {
    expect(buildAnswer('combinatorics', many('24\n 6'))).toEqual({ items: [24, 6] });
    expect(buildAnswer('geometry', many('3\n4', { unit: 'см' }))).toEqual({ items: ['3', '4'], unit: 'см' });
    expect(buildAnswer('combinatorics', many(' \n '))).toBeNull();
  });

  it('keeps numeric single-valued', () => {
    expect(supportsMultiple('numeric')).toBe(false);
    expect(supportsMultiple('expression')).toBe(false);
    for (const type of ['combinatorics', 'geometry', 'logic'] as const) {
      expect(supportsMultiple(type)).toBe(true);
    }
  });

  it('validates every line', () => {
    expect(validateAnswer('geometry', many('1\nabc'))).toBe('number');
    expect(validateAnswer('geometry', many('1\n7/12'))).toBeNull();
    expect(validateAnswer('combinatorics', many('24\n2,5'))).toBe('integer');
    expect(validateAnswer('combinatorics', many('24\n6'))).toBeNull();
  });

  it('prefills stored items and drops them for numeric', () => {
    expect(answerInputFrom('combinatorics', { items: [24, 6] })).toEqual({ input: many('24\n6'), dropped: false });
    expect(answerInputFrom('geometry', { items: ['3', '4'], unit: 'см' }).input).toEqual(many('3\n4', { unit: 'см' }));
    expect(answerInputFrom('numeric', { items: [1, 2] })).toEqual({ input: input({}), dropped: true });
  });
});

describe('expression answers', () => {
  it('takes one free-form string, line breaks kept', () => {
    expect(validateAnswer('expression', input({ value: '1+2+3+4-5=5' }))).toBeNull();
    expect(buildAnswer('expression', input({ value: ' 1+2-3 ' }))).toEqual({ value: '1+2-3' });
    expect(buildAnswer('expression', input({ value: ' a=b\nc=d \n' }))).toEqual({ value: 'a=b\nc=d' });
    expect(buildAnswer('expression', input({ multiple: true, text: 'ignored', value: 'x\ny' }))).toEqual({ value: 'x\ny' });
    expect(answerInputFrom('expression', { value: 'a\nb' }).input).toEqual(input({ value: 'a\nb' }));
    expect(answerInputFrom('expression', { items: ['1', '2'] })).toEqual({ input: input({}), dropped: true });  });
});

describe('validateAnswer', () => {
  it('accepts integers, decimals with comma and fractions', () => {
    for (const value of ['12', '-3,5', '7/12', '3.5']) {
      expect(validateAnswer('numeric', input({ value }))).toBeNull();
    }
  });

  it('rejects text, a zero divisor and a decimal fraction part', () => {
    for (const value of ['abc', '1/0', '1,5/2']) {
      expect(validateAnswer('numeric', input({ value }))).toBe('number');
    }
  });

  it('rejects decimals for combinatorics', () => {
    expect(validateAnswer('combinatorics', input({ value: '2,5' }))).toBe('integer');
    expect(validateAnswer('combinatorics', input({ value: '-2' }))).toBe('integer');
    expect(validateAnswer('combinatorics', input({ value: '24' }))).toBeNull();
  });

  it('treats an empty answer as fine and logic as exactly one of text and items', () => {
    expect(validateAnswer('numeric', input({}))).toBeNull();
    expect(validateAnswer('logic', input({ text: 'да' }))).toBeNull();
    expect(validateAnswer('logic', input({ multiple: true, text: ' \n ' }))).toBeNull();
  });
});

describe('answerInputFrom', () => {
  it('prefills a stored answer that fits the type', () => {
    expect(answerInputFrom('numeric', { value: '92' })).toEqual({ input: input({ value: '92' }), dropped: false });
    expect(answerInputFrom('geometry', { value: '3', unit: 'см' }).input).toEqual(input({ value: '3', unit: 'см' }));
    expect(answerInputFrom('logic', { items: ['a', 'b'] }).input).toEqual(input({ multiple: true, text: 'a\nb' }));
    expect(answerInputFrom('logic', { text: 'да' }).input).toEqual(input({ text: 'да' }));
  });

  it('starts empty and says so when the stored answer does not fit', () => {
    expect(answerInputFrom('numeric', { text: 'x' })).toEqual({ input: input({}), dropped: true });
  });

  it('is not a drop when there is only the needs_answer placeholder', () => {
    expect(answerInputFrom('logic', { needs_answer: true })).toEqual({ input: input({}), dropped: false });
    expect(answerInputFrom('logic', null)).toEqual({ input: input({}), dropped: false });
  });
});

describe('isRetypable', () => {
  it('is true only for candidate or rejected math exercises of the five types', () => {
    expect(RETYPABLE_TYPES).toEqual(['numeric', 'expression', 'combinatorics', 'logic', 'geometry']);
    expect(isRetypable(makeExercise({ status: 'candidate', task_type_code: 'expression' }))).toBe(true);
    expect(isRetypable(makeExercise({ status: 'rejected', task_type_code: 'expression' }))).toBe(true);
    expect(isRetypable(makeExercise({ status: 'approved', task_type_code: 'expression' }))).toBe(false);
    expect(isRetypable(makeExercise({ status: 'candidate', task_type_code: 'partition' }))).toBe(false);
    expect(isRetypable(makeExercise({ status: 'candidate', subject_code: 'spelling', task_type_code: 'anagram' }))).toBe(false);
  });
});
