import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useTranslation } from '@/shared/i18n';
import { Button } from './button';

export function Pager(props: PagerProps) {
  const { t } = useTranslation();
  const { page, total } = props;
  return (
    <div className="flex items-center gap-1">
      <Button variant="ghost" size="icon" aria-label={t('books.prevPage')} disabled={page <= 1} onClick={() => props.onChange(page - 1)}>
        <ChevronLeft className="size-5" />
      </Button>
      <span className="text-sm font-medium">{t('books.pageOf', { page, total })}</span>
      <Button variant="ghost" size="icon" aria-label={t('books.nextPage')} disabled={page >= total} onClick={() => props.onChange(page + 1)}>
        <ChevronRight className="size-5" />
      </Button>
    </div>
  );
}

export interface PagerProps {
  page: number;
  total: number;
  onChange: (page: number) => void;
}
