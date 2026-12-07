import { useState } from 'react';
import { splitApprovable, useBulkApprove, useGenerateExercises } from '@/entities/exercise';
import { ExerciseReviewItem } from '@/features/exercise-edit';
import { GenerateForm } from '@/features/exercise-generate';
import type { Schema } from '@/shared/api';
import { ApiError } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { reportError } from '@/shared/lib';
import { Button, Card } from '@/shared/ui';

export function ExerciseGenerator() {
  const { t } = useTranslation();
  const generate = useGenerateExercises();
  const approve = useBulkApprove();
  const [last, setLast] = useState<Schema<'PromptGenerateRequest'> | null>(null);
  const [results, setResults] = useState<Schema<'ExerciseRead'>[]>([]);
  const [error, setError] = useState<string | null>(null);

  const run = async (request: Schema<'PromptGenerateRequest'>) => {
    setLast(request);
    setError(null);
    try {
      setResults(await generate.mutateAsync(request));
    } catch (cause) {
      const detail = cause instanceof ApiError && cause.status === 422 ? errorDetail(cause) : null;
      setError(detail === null ? t('generate.unavailable') : t('generate.rewrite', { detail }));
    }
  };

  const patch = (id: string, changes: Partial<Schema<'ExerciseRead'>>) =>
    setResults((current) => current.map((item) => (item.id === id ? { ...item, ...changes } : item)));

  const approveAll = async () => {
    const { ids } = splitApprovable(results);
    try {
      await approve.mutateAsync(ids);
      ids.forEach((id) => patch(id, { status: 'approved' }));
    } catch (cause) {
      reportError(cause, t('books.saveFailed'));
    }
  };

  const hasCandidates = results.some((item) => item.status === 'candidate');
  return (
    <div className="flex flex-col gap-6">
      <Card className="p-5">
        <GenerateForm pending={generate.isPending} onSubmit={run} />
      </Card>
      {error && (
        <p role="alert" className="rounded-lg bg-bad-soft p-3 text-sm text-bad-fg">
          {error}
        </p>
      )}
      {results.length > 0 && (
        <section aria-label={t('generate.resultTitle')} className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-semibold">{t('generate.resultTitle')}</h2>
            <div className="flex gap-2">
              <Button variant="outline" disabled={generate.isPending || !last} onClick={() => last && run(last)}>
                {t('generate.more')}
              </Button>
              <Button disabled={!hasCandidates || approve.isPending} onClick={approveAll}>
                {t('generate.approveAll')}
              </Button>
            </div>
          </div>
          <p className="text-sm text-muted-foreground">{t('generate.resultHint')}</p>
          {results.map((exercise, index) => (
            <ExerciseReviewItem
              key={exercise.id}
              exercise={exercise}
              n={String(index + 1)}
              onResolved={(id, status) => patch(id, { status })}
              onSaved={(saved) => patch(saved.id, saved)}
            />
          ))}
        </section>
      )}
    </div>
  );
}

function errorDetail(error: ApiError): string {
  return typeof error.detail === 'string' ? error.detail : '';
}
