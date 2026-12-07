import i18next from 'i18next';
import { initReactI18next } from 'react-i18next';
import { ru } from './locales/ru';

export { useTranslation } from 'react-i18next';
export const i18n = i18next;

export const LOCALES = { ru: { translation: ru } };

export function initI18n(): typeof i18next {
  if (!i18next.isInitialized) {
    i18next.use(initReactI18next).init({
      resources: LOCALES,
      lng: 'ru',
      fallbackLng: 'ru',
      interpolation: { escapeValue: false },
      returnNull: false,
    });
  }
  return i18next;
}
