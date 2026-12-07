import { useAtom } from 'jotai';
import { Moon, Sun } from 'lucide-react';
import { applyTheme } from '@/shared/config';
import { useTranslation } from '@/shared/i18n';
import { themeAtom } from '@/shared/model';
import { Button } from '@/shared/ui';

export function ThemeToggle() {
  const { t } = useTranslation();
  const [theme, setTheme] = useAtom(themeAtom);
  const toggle = () => {
    const next = theme === 'dark' ? 'light' : 'dark';
    applyTheme(next);
    setTheme(next);
  };
  return (
    <Button variant="ghost" size="icon" aria-label={t('nav.toggleTheme')} onClick={toggle} className="ml-auto text-ink-3">
      {theme === 'dark' ? <Sun className="size-[18px]" /> : <Moon className="size-[18px]" />}
    </Button>
  );
}
