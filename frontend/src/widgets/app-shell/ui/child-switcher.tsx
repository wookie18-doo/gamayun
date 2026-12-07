import { ChevronDown } from 'lucide-react';
import { useSelectedChild } from '@/entities/child';
import { useTranslation } from '@/shared/i18n';
import { childCaption } from '@/shared/lib';
import { Button, DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/shared/ui';

export function ChildSwitcher() {
  const { t } = useTranslation();
  const { child, children, setChildId } = useSelectedChild();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" aria-label={t('nav.switchChild')} className="h-auto w-full justify-between py-2.5">
          <span className="flex flex-col items-start gap-0.5 text-left">
            <span className="text-sm font-semibold">{child ? child.first_name : t('nav.noChildren')}</span>
            <span className="text-xs font-normal text-muted-foreground">{(child && childCaption(child.profile)) || t('nav.child')}</span>
          </span>
          <ChevronDown className="size-[18px]" aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-56">
        {children.map((item) => (
          <DropdownMenuItem key={item.id} onSelect={() => setChildId(item.id)}>
            {item.first_name} {item.last_name}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
