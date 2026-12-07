import { BarChart3, BookOpen, CalendarDays, CircleCheck, Feather, Sparkles, SlidersHorizontal, Users } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { useSelectedChild } from '@/entities/child';
import { useReviewQueue } from '@/entities/review';
import { useTranslation } from '@/shared/i18n';
import { cn } from '@/shared/lib';
import { ChildSwitcher } from './child-switcher';
import { UserBlock } from './user-block';

const ITEMS: NavItem[] = [
  { to: '/week', key: 'nav.week', icon: CalendarDays },
  { to: '/review', key: 'nav.review', icon: CircleCheck, badge: true },
  { to: '/plan', key: 'nav.plan', icon: SlidersHorizontal },
  { to: '/books', key: 'nav.books', icon: BookOpen },
  { to: '/generate', key: 'nav.generate', icon: Sparkles },
  { to: '/progress', key: 'nav.progress', icon: BarChart3 },
  { to: '/family', key: 'nav.family', icon: Users },
];

export function Sidebar() {
  const { t } = useTranslation();
  const { child } = useSelectedChild();
  const queue = useReviewQueue(child?.id);
  const pending = queue.data?.length ?? 0;
  return (
    <aside className="flex w-full flex-col gap-6 border-r border-border bg-card px-4 py-6 md:min-h-screen md:w-[248px] md:shrink-0">
      <div className="flex items-center gap-2.5 px-2">
        <div className="flex size-9 items-center justify-center rounded-[10px] bg-primary text-primary-foreground">
          <Feather className="size-[22px]" aria-hidden />
        </div>
        <span className="text-[19px] font-bold tracking-tight">{t('common.appName')}</span>
      </div>
      <ChildSwitcher />
      <nav aria-label={t('nav.label')} className="flex flex-col gap-0.5">
        {ITEMS.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) =>
              cn(
                'flex min-h-11 items-center gap-3 rounded-[10px] px-3 text-[15px] font-medium transition-colors',
                isActive ? 'bg-accent-soft text-accent-fg' : 'text-ink-2 hover:bg-subtle hover:text-ink',
              )
            }
          >
            <item.icon className="size-5" aria-hidden />
            <span className="flex-1">{t(item.key)}</span>
            {item.badge && pending > 0 && (
              <span
                aria-label={t('nav.queueBadge', { count: pending })}
                className="inline-flex h-6 items-center rounded-full bg-primary px-2 text-xs font-medium text-primary-foreground"
              >
                {pending}
              </span>
            )}
          </NavLink>
        ))}
      </nav>
      <UserBlock />
    </aside>
  );
}

interface NavItem {
  to: string;
  key: string;
  icon: LucideIcon;
  badge?: boolean;
}
