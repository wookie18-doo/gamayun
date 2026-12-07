import { useState } from 'react';
import {
  ExerciseCard, useBulkApprove, useCreateVariant, useDeleteExercise, useRejectExercises, useExercises, useExerciseTranslations,
  useTranslateExercise,
} from '@/entities/exercise';
import type { ExerciseFilters } from '@/entities/exercise';
import { subjectMeta, useSubjects } from '@/entities/subject';
import { ExerciseEditDialog } from '@/features/exercise-edit';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { publishToast, reportError } from '@/shared/lib';
import {
  Button, Checkbox, ConfirmDialog, EmptyState, ErrorState, Input, LoadingBlock, NativeSelect, Sheet, SheetContent, SheetHeader, SheetTitle,
} from '@/shared/ui';

type StatusFilter = Schema<'ExerciseStatus'> | 'all';

export function ExerciseBase() {
  const { t } = useTranslation();
  const subjects = useSubjects();
  const [status, setStatus] = useState<StatusFilter>('candidate');
  const [subject, setSubject] = useState('');
  const [language, setLanguage] = useState('');
  const [query, setQuery] = useState('');
  const [unchecked, setUnchecked] = useState<string[]>([]);
  const [editing, setEditing] = useState<Schema<'ExerciseRead'> | null>(null);
  const [translating, setTranslating] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<Schema<'ExerciseRead'> | null>(null);

  const filters: ExerciseFilters = {
    status: status === 'all' ? undefined : status,
    subject: subject || undefined,
    language: (language || undefined) as ExerciseFilters['language'],
    q: query || undefined,
    limit: 50,
  };
  const list = useExercises(filters);
  const approve = useBulkApprove();
  const reject = useRejectExercises();
  const remove = useDeleteExercise();
  const variant = useCreateVariant();

  const items = list.data ?? [];
  const candidates = items.filter((item) => item.status === 'candidate');
  const selected = candidates.filter((item) => !unchecked.includes(item.id));
  const fail = (error: unknown) => reportError(error, t('books.saveFailed'));

  return (
    <div className="flex flex-col gap-4">
      <div role="group" aria-label={t('books.baseFilters')} className="flex flex-wrap items-center gap-2">
        <NativeSelect aria-label={t('books.statusFilter')} value={status} onChange={(e) => setStatus(e.target.value as StatusFilter)}>
          <option value="candidate">{t('books.statusCandidate')}</option>
          <option value="approved">{t('books.statusApproved')}</option>
          <option value="rejected">{t('books.statusRejected')}</option>
          <option value="all">{t('common.all')}</option>
        </NativeSelect>
        <NativeSelect aria-label={t('books.subject')} value={subject} onChange={(e) => setSubject(e.target.value)}>
          <option value="">{t('books.allSubjects')}</option>
          {subjects.data?.map((item) => (
            <option key={item.code} value={item.code}>
              {item.name}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect aria-label={t('books.language')} value={language} onChange={(e) => setLanguage(e.target.value)}>
          <option value="">{t('books.allLanguages')}</option>
          <option value="ru">ru</option>
          <option value="sl">sl</option>
          <option value="en">en</option>
        </NativeSelect>
        <Input aria-label={t('books.search')} placeholder={t('books.search')} className="w-60" value={query} onChange={(e) => setQuery(e.target.value)} />
        {candidates.length > 0 && (
          <Button
            className="ml-auto"
            disabled={selected.length === 0 || approve.isPending}
            onClick={() => approve.mutateAsync(selected.map((item) => item.id)).catch(fail)}
          >
            {t('books.approveSelected', { count: selected.length })}
          </Button>
        )}
      </div>
      {list.isLoading && <LoadingBlock />}
      {list.isError && <ErrorState onRetry={() => list.refetch()} />}
      {list.isSuccess && items.length === 0 && <EmptyState title={t('books.noResults')} />}
      <ul className="flex flex-col gap-2">
        {items.map((exercise) => (
          <li key={exercise.id} className="flex items-start gap-3 rounded-lg border p-3">
            {exercise.status === 'candidate' && (
              <Checkbox
                aria-label={t('books.selectExercise', { n: exercise.number_in_book ?? exercise.id.slice(0, 4) })}
                checked={!unchecked.includes(exercise.id)}
                onCheckedChange={(value) =>
                  setUnchecked((prev) => (value === true ? prev.filter((id) => id !== exercise.id) : [...prev, exercise.id]))
                }
              />
            )}
            <div className="flex min-w-0 flex-1 flex-col gap-1.5">
              <div className="flex flex-wrap gap-1.5 text-xs">
                <span className="rounded-full bg-subtle px-2 py-0.5">{subjectMeta(exercise.subject_code).label}</span>
                <span className="rounded-full bg-subtle px-2 py-0.5">{t('week.level', { level: exercise.level })}</span>
                <span className="rounded-full bg-subtle px-2 py-0.5">{exercise.language}</span>
                {exercise.needs_answer && <span className="rounded-full bg-warn-soft px-2 py-0.5 text-warn-fg">{t('books.needsAnswer')}</span>}
              </div>
              <ExerciseCard exercise={exercise} compact showAnswer />
            </div>
            <div className="flex shrink-0 flex-wrap justify-end gap-1.5">
              <Button size="sm" variant="outline" onClick={() => setEditing(exercise)}>
                {t('common.edit')}
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={variant.isPending}
                onClick={() => variant.mutateAsync({ id: exercise.id, body: { level_delta: 0 } }).catch(fail)}
              >
                {t('books.variant')}
              </Button>
              <Button size="sm" variant="outline" onClick={() => setTranslating(exercise.id)}>
                {t('books.translations')}
              </Button>
              {exercise.status === 'candidate' && (
                <Button size="sm" variant="ghost" className="text-bad-fg" onClick={() => reject.mutateAsync([exercise.id]).catch(fail)}>
                  {t('books.reject')}
                </Button>
              )}
              {exercise.status === 'rejected' && (
                <>
                  <Button
                    size="sm"
                    disabled={exercise.needs_answer || approve.isPending}
                    onClick={() => approve.mutateAsync([exercise.id]).catch(fail)}
                  >
                    {t('books.approveOne')}
                  </Button>
                  <Button size="sm" variant="ghost" className="text-bad-fg" onClick={() => setDeleting(exercise)}>
                    {t('common.delete')}
                  </Button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={deleting !== null}
        destructive
        title={t('books.deleteExerciseConfirm')}
        description={t('books.deleteExerciseHint')}
        confirmLabel={t('common.delete')}
        pending={remove.isPending}
        onCancel={() => setDeleting(null)}
        onConfirm={() => deleting && remove.mutateAsync(deleting.id).catch(fail).finally(() => setDeleting(null))}
      />
      {editing && <ExerciseEditDialog exercise={editing} onClose={() => setEditing(null)} />}
      {translating && <TranslationsSheet exerciseId={translating} onClose={() => setTranslating(null)} />}
    </div>
  );
}

function TranslationsSheet(props: TranslationsSheetProps) {
  const { t } = useTranslation();
  const list = useExerciseTranslations(props.exerciseId);
  const translate = useTranslateExercise();
  return (
    <Sheet open onOpenChange={(open) => !open && props.onClose()}>
      <SheetContent>
        <SheetHeader>
          <SheetTitle>{t('books.translations')}</SheetTitle>
        </SheetHeader>
        <div className="flex flex-col gap-3 p-4">
          {list.isLoading && <LoadingBlock rows={2} />}
          {list.data?.length === 0 && <p className="text-sm text-muted-foreground">{t('books.noTranslations')}</p>}
          {list.data?.map((item) => (
            <div key={item.id} className="rounded-lg border p-3">
              <span className="text-xs text-muted-foreground">{item.language}</span>
              <ExerciseCard exercise={item} compact />
            </div>
          ))}
          <div className="flex gap-2">
            {['ru', 'sl', 'en'].map((language) => (
              <Button
                key={language}
                size="sm"
                variant="outline"
                disabled={translate.isPending}
                onClick={() =>
                  translate
                    .mutateAsync({ id: props.exerciseId, language })
                    .then(() => publishToast({ kind: 'success', message: t('books.translateStarted') }))
                    .catch((error: unknown) => reportError(error, t('books.saveFailed')))
                }
              >
                {t('books.translate')} → {language}
              </Button>
            ))}
          </div>
        </div>
      </SheetContent>
    </Sheet>
  );
}

interface TranslationsSheetProps {
  exerciseId: string;
  onClose: () => void;
}
