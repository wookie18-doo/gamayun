import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useBook, useDeleteBook, useTranslateBook, useUpdateBook } from '@/entities/book';
import { can, useMe } from '@/entities/session';
import { subjectMeta } from '@/entities/subject';
import { useTranslation } from '@/shared/i18n';
import { gradeLabel, publishToast, reportError, trackLabel } from '@/shared/lib';
import { Button, Card, ConfirmDialog, ErrorState, LoadingBlock } from '@/shared/ui';
import { BookReader } from './book-reader';

export function BookDetail(props: BookDetailProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: book, isLoading, isError, refetch } = useBook(props.bookId);
  const me = useMe();
  const update = useUpdateBook();
  const remove = useDeleteBook();
  const translate = useTranslateBook();
  const [confirm, setConfirm] = useState(false);
  const canManage = can(me.data?.role, 'content:manage');

  if (isLoading) {
    return <LoadingBlock rows={2} />;
  }
  if (isError || !book) {
    return <ErrorState onRetry={() => refetch()} />;
  }
  const target = book.language === 'ru' ? 'sl' : 'ru';
  const deleteBook = async () => {
    try {
      await remove.mutateAsync(book.id);
      setConfirm(false);
      navigate('/books');
    } catch (error) {
      reportError(error, t('books.saveFailed'));
      setConfirm(false);
    }
  };

  return (
    <Card className="gap-4 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 className="text-xl font-semibold">{book.title}</h2>
          <p className="text-sm text-muted-foreground">
            {[book.author, subjectMeta(book.subject_code).label, gradeLabel(book.grade), trackLabel(book.track), book.language, t('books.pages', { count: book.pages_count })]
              .filter(Boolean)
              .join(' · ')}
          </p>
        </div>
        {canManage && book.status === 'ready' && (
          <div className="flex flex-wrap gap-2">
            <div role="group" aria-label={t('books.visibility')} className="flex gap-1.5">
              <Button
                size="sm"
                variant={book.visibility === 'family' ? 'default' : 'outline'}
                aria-pressed={book.visibility === 'family'}
                onClick={() => update.mutate({ id: book.id, body: { visibility: 'family' } })}
              >
                {t('books.familyOnly')}
              </Button>
              <Button
                size="sm"
                variant={book.visibility === 'public' ? 'default' : 'outline'}
                aria-pressed={book.visibility === 'public'}
                onClick={() => update.mutate({ id: book.id, body: { visibility: 'public' } })}
              >
                {t('books.makePublic')}
              </Button>
            </div>
            <Button
              variant="outline"
              disabled={translate.isPending}
              onClick={() =>
                translate
                  .mutateAsync({ id: book.id, language: target })
                  .then(() => publishToast({ kind: 'success', message: t('books.translateStarted') }))
                  .catch((error: unknown) => reportError(error, t('books.saveFailed')))
              }
            >
              {t('books.translateTo', { language: target })}
            </Button>
          </div>
        )}
      </div>
      {(book.status === 'uploaded' || book.status === 'importing') && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-subtle p-3">
          <p className="text-sm">{t(`books.status.${book.status}`)}…</p>
          {canManage && book.status === 'importing' && (
            <Button asChild>
              <Link to={`/books/${book.id}/review`}>{t('books.checkTasks')}</Link>
            </Button>
          )}
        </div>
      )}
      {book.status === 'failed' && (
        <div role="alert" className="flex flex-col items-start gap-2 rounded-lg border border-dashed p-4">
          <p className="font-medium text-bad-fg">{t('books.failedTitle')}</p>
          <p className="text-sm text-muted-foreground">{t('books.failedHint')}</p>
          {canManage && (
            <Button variant="destructive" onClick={() => setConfirm(true)}>
              {t('books.deleteBook')}
            </Button>
          )}
        </div>
      )}
      {book.status === 'ready' && <BookReader key={book.id} book={book} />}
      {canManage && book.status !== 'failed' && (
        <div>
          <Button variant="ghost" className="text-bad-fg" onClick={() => setConfirm(true)}>
            {t('books.deleteBook')}
          </Button>
        </div>
      )}
      <ConfirmDialog
        open={confirm}
        destructive
        title={t('books.deleteConfirm')}
        confirmLabel={t('books.deleteBook')}
        pending={remove.isPending}
        onConfirm={deleteBook}
        onCancel={() => setConfirm(false)}
      />
    </Card>
  );
}

export interface BookDetailProps {
  bookId: string;
}
