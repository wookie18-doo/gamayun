import { initI18n } from '@/shared/i18n';
import { ApiError, errorMessage } from './errors';

beforeAll(() => {
  initI18n();
});

describe('errorMessage', () => {
  it('localizes the known backend details', () => {
    expect(errorMessage(new ApiError(422, 'x', 'the plan of the child has no subjects'), 'fallback')).toBe(
      'У ребёнка пока нет плана: добавьте предметы на странице «План»',
    );
    expect(errorMessage(new ApiError(422, 'x', 'subject shares must add up to 100'), 'fallback')).toBe(
      'Доли предметов должны давать в сумме 100%',
    );
  });

  it('keeps unknown details raw and falls back without a detail', () => {
    expect(errorMessage(new ApiError(409, 'x', 'something new'), 'fallback')).toBe('something new');
    expect(errorMessage(new ApiError(500, 'x'), 'fallback')).toBe('fallback');
    expect(errorMessage(new Error('boom'), 'fallback')).toBe('fallback');
  });
});
