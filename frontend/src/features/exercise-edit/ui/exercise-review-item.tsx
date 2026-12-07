import { Pencil } from 'lucide-react';
import { useState } from 'react';
import { useInvalidateBooks } from '@/entities/book';
import { ExerciseCard, useBulkApprove, useRejectExercises } from '@/entities/exercise';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { reportError } from '@/shared/lib';
import { Button, Checkbox } from '@/shared/ui';
import { ExerciseEditDialog } from './exercise-edit-dialog';

export function ExerciseReviewItem(props: ExerciseReviewItemProps) {
  const { t } = useTranslation();
  const { exercise, n } = props;
  const approve = useBulkApprove();
  const reject = useRejectExercises();
  const invalidateBooks = useInvalidateBooks();
  const [editing, setEditing] = useState(false);
  const isCandidate = exercise.status === 'candidate';
  const busy = approve.isPending || reject.isPending;

  const resolve = (status: 'approved' | 'rejected') => {
    const run = status === 'approved' ? approve.mutateAsync([exercise.id]) : reject.mutateAsync([exercise.id]);
    run
      .then(() => {
        props.onResolved?.(exercise.id, status);
        return invalidateBooks();
      })
      .catch((error: unknown) => reportError(error, t('books.saveFailed')));
  };

  return (
    <div className="flex items-start gap-3 rounded-lg border p-3">
      {isCandidate && props.onSelectedChange && (
        <Checkbox
          aria-label={t('books.selectExercise', { n })}
          checked={props.selected}
          onCheckedChange={(value) => props.onSelectedChange?.(value === true)}
        />
      )}
      {!isCandidate && (
        <span
          className={`rounded-full px-2 py-0.5 text-xs ${exercise.status === 'approved' ? 'bg-ok-soft text-ok-fg' : 'bg-bad-soft text-bad-fg'}`}
        >
          {t(`books.status${exercise.status === 'approved' ? 'Approved' : 'Rejected'}`)}
        </span>
      )}
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="font-mono">№{n}</span>
          <span className="rounded-full bg-subtle px-2 py-0.5">{t('week.level', { level: exercise.level })}</span>
          {exercise.needs_answer && <span className="rounded-full bg-warn-soft px-2 py-0.5 text-warn-fg">{t('books.needsAnswer')}</span>}
        </div>
        <ExerciseCard exercise={exercise} compact showAnswer />
      </div>
      <div className="flex shrink-0 items-center gap-1">
        {(isCandidate || exercise.status === 'rejected') && (
          <Button size="sm" disabled={busy || exercise.needs_answer} onClick={() => resolve('approved')}>
            {t('books.approveOne')}
          </Button>
        )}
        {isCandidate && (
          <Button size="sm" variant="ghost" className="text-bad-fg" disabled={busy} onClick={() => resolve('rejected')}>
            {t('books.reject')}
          </Button>
        )}
        <Button variant="ghost" size="icon" aria-label={t('books.editExercise', { n })} onClick={() => setEditing(true)}>
          <Pencil className="size-[18px]" />
        </Button>
      </div>
      {editing && <ExerciseEditDialog exercise={exercise} onClose={() => setEditing(false)} onSaved={props.onSaved} />}
    </div>
  );
}

export interface ExerciseReviewItemProps {
  exercise: Schema<'ExerciseRead'>;
  n: string;
  selected?: boolean;
  onSelectedChange?: (selected: boolean) => void;
  onResolved?: (id: string, status: 'approved' | 'rejected') => void;
  onSaved?: (exercise: Schema<'ExerciseRead'>) => void;
}
