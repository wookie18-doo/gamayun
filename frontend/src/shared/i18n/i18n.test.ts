import { i18n, initI18n } from './index';

describe('i18n', () => {
  it('translates nav keys to Russian', () => {
    initI18n();
    expect(i18n.t('nav.week')).toBe('Неделя');
    expect(i18n.language).toBe('ru');
  });

  it('falls back to Russian for unknown languages', () => {
    initI18n();
    i18n.changeLanguage('sl');
    expect(i18n.t('nav.review')).toBe('Проверка');
    i18n.changeLanguage('ru');
  });
});
