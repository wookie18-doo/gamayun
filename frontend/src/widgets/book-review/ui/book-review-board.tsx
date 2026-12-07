import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useBookReview, useInvalidateBooks } from '@/entities/book';
import { splitApprovable, useBulkApprove } from '@/entities/exercise';
import { ExerciseReviewItem } from '@/features/exercise-edit';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { reportError } from '@/shared/lib';
import { Button, Card, ConfirmDialog, ErrorState, LoadingBlock, Pager } from '@/shared/ui';

const BULK_LIMIT = 500;

export function BookReviewBoard(props: BookReviewBoardProps) {
  const { t } = useTranslation();
  const review = useBookReview(props.bookId);
  const approve = useBulkApprove();
  const invalidateBooks = useInvalidateBooks();
  const [page, setPage] = useState(1);
  const [skipped, setSkipped] = useState(0);
  const [confirm, setConfirm] = useState(false);
  const { book } = review;
  const total = Math.max(book.data?.pages_count ?? 0, 1);
  const current = review.pages[page - 1];

  if (review.loading) {
    return <LoadingBlock rows={3} />;
  }
  if (book.isError || !book.data) {
    return <ErrorState onRetry={() => book.refetch()} />;
  }
  if (book.data.pages_count === 0) {
    return <p className="rounded-lg bg-subtle p-3 text-sm">{t('bookReview.waiting')}</p>;
  }

  const approveIds = async (exercises: typeof review.candidates) => {
    const { ids, skipped: left } = splitApprovable(exercises);
    setSkipped(left);
    try {
      for (let start = 0; start < ids.length; start += BULK_LIMIT) {
        await approve.mutateAsync(ids.slice(start, start + BULK_LIMIT));
      }
      await invalidateBooks();
    } catch (error) {
      reportError(error, t('books.saveFailed'));
    }
  };

  const done = review.pending === 0 && !review.recognizing;
  if (done) {
    return (
      <Card className="items-start gap-3 p-6">
        <h2 className="text-xl font-semibold">{t('bookReview.doneTitle')}</h2>
        <p className="text-sm text-muted-foreground">{t('bookReview.doneHint')}</p>
        <Button asChild>
          <Link to={`/books/${props.bookId}`}>{t('bookReview.backToBook')}</Link>
        </Button>
      </Card>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="text-sm font-medium">{t('bookReview.remaining', { count: review.pending })}</span>
        <Button variant="outline" disabled={approve.isPending || review.pending === 0} onClick={() => setConfirm(true)}>
          {t('bookReview.bookApproveAll')}
        </Button>
      </div>
      {skipped > 0 && <p className="rounded-lg bg-warn-soft p-3 text-sm text-warn-fg">{t('bookReview.skipped', { count: skipped })}</p>}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Pager page={page} total={total} onChange={(next) => setPage(Math.min(Math.max(next, 1), total))} />
        <Button disabled={approve.isPending || !current?.exercises.length} onClick={() => approveIds(current?.exercises ?? [])}>
          {t('bookReview.pageApproveAll')}
        </Button>
      </div>
      {current && (
        <div className="grid gap-4 lg:grid-cols-2">
          <img src={current.image_url} alt={t('books.scan')} className="w-full rounded-lg border object-contain" />
          <PageTasks key={`${props.bookId}-${page}`} page={current} />
        </div>
      )}
      <ConfirmDialog
        open={confirm}
        title={t('bookReview.bookApproveConfirm')}
        description={t('bookReview.bookApproveHint')}
        confirmLabel={t('bookReview.bookApproveAll')}
        pending={approve.isPending}
        onCancel={() => setConfirm(false)}
        onConfirm={() => approveIds(review.candidates).finally(() => setConfirm(false))}
      />
    </div>
  );
}

function PageTasks(props: PageTasksProps) {
  const { t } = useTranslation();
  const { page } = props;
  if (page.kind === null) {
    return (
      <div role="status" aria-busy="true" className="flex flex-col gap-3">
        <p className="text-sm text-muted-foreground">{t('bookReview.recognizing')}</p>
        <LoadingBlock rows={3} />
      </div>
    );
  }
  if (page.exercises.length === 0) {
    return <p className="text-sm text-muted-foreground">{t('bookReview.noTasks')}</p>;
  }
  return (
    <div className="flex flex-col gap-3">
      {page.exercises.map((exercise, index) => (
        <ExerciseReviewItem key={exercise.id} exercise={exercise} n={exercise.number_in_book ?? String(index + 1)} />
      ))}
    </div>
  );
}

export interface BookReviewBoardProps {
  bookId: string;
}

interface PageTasksProps {
  page: Schema<'BookPageRead'>;
}
