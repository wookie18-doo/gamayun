import { LogOut } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useAuth, useMe } from '@/entities/session';
import { useTranslation } from '@/shared/i18n';
import { Button } from '@/shared/ui';
import { ThemeToggle } from './theme-toggle';

export function UserBlock() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const { logout } = useAuth();
  const navigate = useNavigate();
  const initials = me ? `${me.first_name[0] ?? ''}${me.last_name[0] ?? ''}`.toUpperCase() : '';
  return (
    <div className="mt-auto flex items-center gap-2.5 border-t border-subtle px-2 pt-3">
      <div className="flex size-9 shrink-0 items-center justify-center rounded-full bg-accent-soft text-sm font-semibold text-accent-fg">
        {initials}
      </div>
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className="truncate text-sm font-semibold">{me?.first_name}</span>
        <span className="text-xs text-muted-foreground">{me ? t(`roles.${me.role}`) : ''}</span>
      </div>
      <ThemeToggle />
      <Button
        variant="ghost"
        size="icon"
        aria-label={t('nav.logout')}
        className="text-ink-3"
        onClick={() => {
          logout();
          navigate('/login', { replace: true });
        }}
      >
        <LogOut className="size-[18px]" />
      </Button>
    </div>
  );
}
