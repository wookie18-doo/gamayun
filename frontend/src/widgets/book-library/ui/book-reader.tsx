import { useState } from 'react';
import { useBookPage, useInvalidateBooks } from '@/entities/book';
import { useBulkApprove } from '@/entities/exercise';
import { ExerciseReviewItem } from '@/features/exercise-edit';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { reportError } from '@/shared/lib';
import { Button, ErrorState, LoadingBlock, Pager } from '@/shared/ui';

export function BookReader(props: BookReaderProps) {
  const { t } = useTranslation();
  const { book } = props;
  const [page, setPage] = useState(1);
  const [view, setView] = useState<'scan' | 'text'>('scan');
  const total = Math.max(book.pages_count, 1);
  const go = (delta: number) => setPage((current) => Math.min(Math.max(current + delta, 1), total));
  const data = useBookPage(book.id, page);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1">
          <Pager page={page} total={total} onChange={(next) => go(next - page)} />
          {data.data?.kind && (
            <span className="ml-2 rounded-full bg-subtle px-2.5 py-0.5 text-xs">{t(`books.pageKind.${data.data.kind}`)}</span>
          )}
        </div>
        <div className="flex gap-1.5">
          <Button size="sm" variant={view === 'scan' ? 'default' : 'outline'} aria-pressed={view === 'scan'} onClick={() => setView('scan')}>
            {t('books.scan')}
          </Button>
          <Button size="sm" variant={view === 'text' ? 'default' : 'outline'} aria-pressed={view === 'text'} onClick={() => setView('text')}>
            {t('books.text')}
          </Button>
        </div>
      </div>
      {data.isLoading && <LoadingBlock rows={2} />}
      {data.isError && <ErrorState onRetry={() => data.refetch()} />}
      {data.data && (
        <div className="grid gap-4 lg:grid-cols-2">
          {view === 'scan' ? (
            <img src={data.data.image_url} alt={t('books.scan')} className="w-full rounded-lg border object-contain" />
          ) : (
            <pre className="whitespace-pre-wrap rounded-lg border bg-subtle p-3 text-sm">{data.data.text ?? t('books.noText')}</pre>
          )}
          <PageExercises key={`${book.id}-${page}`} exercises={data.data.exercises} />
        </div>
      )}
    </div>
  );
}

function PageExercises(props: PageExercisesProps) {
  const { t } = useTranslation();
  const approve = useBulkApprove();
  const [unchecked, setUnchecked] = useState<string[]>([]);
  const invalidateBooks = useInvalidateBooks();
  const candidates = props.exercises.filter((item) => item.status === 'candidate');
  const selected = candidates.filter((item) => !unchecked.includes(item.id));

  if (props.exercises.length === 0) {
    return <p className="text-sm text-muted-foreground">{t('books.noExercises')}</p>;
  }
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm text-muted-foreground">{t('books.selectAll', { count: props.exercises.length })}</span>
        <Button
          disabled={selected.length === 0 || approve.isPending}
          onClick={() =>
            approve
              .mutateAsync(selected.map((item) => item.id))
              .then(() => invalidateBooks())
              .catch((error: unknown) => reportError(error, t('books.saveFailed')))
          }
        >
          {t('books.approveSelected', { count: selected.length })}
        </Button>
      </div>
      {props.exercises.map((exercise, index) => (
        <ExerciseReviewItem
          key={exercise.id}
          exercise={exercise}
          n={exercise.number_in_book ?? String(index + 1)}
          selected={!unchecked.includes(exercise.id)}
          onSelectedChange={(value) =>
            setUnchecked((prev) => (value ? prev.filter((id) => id !== exercise.id) : [...prev, exercise.id]))
          }
        />
      ))}
    </div>
  );
}

export interface BookReaderProps {
  book: Schema<'BookRead'>;
}

interface PageExercisesProps {
  exercises: Schema<'ExerciseRead'>[];
}
