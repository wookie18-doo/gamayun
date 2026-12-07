import { ArrowLeft } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { can, useMe } from '@/entities/session';
import { useTranslation } from '@/shared/i18n';
import { EmptyState, LoadingBlock } from '@/shared/ui';
import { BookReviewBoard } from '@/widgets/book-review';

export function BookReviewPage() {
  const { t } = useTranslation();
  const { bookId } = useParams();
  const me = useMe();
  const allowed = can(me.data?.role, 'content:manage');
  return (
    <>
      <header className="flex flex-col gap-2">
        <Link to={bookId ? `/books/${bookId}` : '/books'} className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="size-4" aria-hidden />
          {t('bookReview.back')}
        </Link>
        <h1 className="text-[28px] font-bold tracking-tight">{t('bookReview.title')}</h1>
      </header>
      {me.isLoading && <LoadingBlock />}
      {me.data && !allowed && <EmptyState title={t('errors.forbidden')} />}
      {allowed && bookId && <BookReviewBoard bookId={bookId} />}
    </>
  );
}
