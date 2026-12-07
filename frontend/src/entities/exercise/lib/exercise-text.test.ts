import { answerText, exerciseText } from './exercise-text';

describe('exerciseText', () => {
  it('prefers instruction plus question', () => {
    expect(exerciseText({ instruction: 'Реши', question: '2+2' })).toBe('Реши\n2+2');
  });

  it('joins list items', () => {
    expect(exerciseText({ items: ['а', 'б'] })).toBe('а\nб');
  });

  it('falls back to JSON for unknown shapes', () => {
    expect(exerciseText({ cells: [[1]] })).toBe('{"cells":[[1]]}');
  });

  it('formats answers from text or items', () => {
    expect(answerText({ text: '4' })).toBe('4');
    expect(answerText({ items: ['x', 'y'] })).toBe('x, y');
    expect(answerText(null)).toBe('');
  });
});
