import { applyTheme, readTheme } from './theme';

describe('theme', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove('dark');
  });

  it('applyTheme dark sets class and storage', () => {
    applyTheme('dark');
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(localStorage.getItem('gamayun.theme')).toBe('dark');
  });

  it('readTheme falls back to light when storage empty', () => {
    expect(readTheme()).toBe('light');
  });

  it('readTheme returns stored dark', () => {
    localStorage.setItem('gamayun.theme', 'dark');
    expect(readTheme()).toBe('dark');
  });
});
