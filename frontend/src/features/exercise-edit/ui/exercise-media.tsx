import { useState } from 'react';
import { useInvalidateBooks } from '@/entities/book';
import { useDeleteExerciseMedia, useReplaceExerciseMedia } from '@/entities/exercise';
import type { Schema } from '@/shared/api';
import { ApiError, errorMessage } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { Button } from '@/shared/ui';

const MAX_FILES = 5;

export function useExerciseMedia(exercise: Schema<'ExerciseRead'>): ExerciseMediaState {
  const { t } = useTranslation();
  const replace = useReplaceExerciseMedia();
  const remove = useDeleteExerciseMedia();
  const invalidateBooks = useInvalidateBooks();
  const [current, setCurrent] = useState<CurrentMedia>({ id: exercise.id, urls: exercise.media_urls });
  const [error, setError] = useState<string | null>(null);

  const run = async (request: Promise<Schema<'ExerciseRead'>>) => {
    setError(null);
    try {
      const saved = await request;
      setCurrent({ id: saved.id, urls: saved.media_urls });
      await invalidateBooks();
    } catch (cause) {
      setError(cause instanceof ApiError && cause.status === 409 ? t('books.mediaApproved') : errorMessage(cause, t('books.saveFailed')));
    }
  };

  return {
    ...current,
    error,
    pending: replace.isPending || remove.isPending,
    canEdit: exercise.status === 'candidate' || exercise.status === 'rejected',
    replace: (files) => (files.length > MAX_FILES ? Promise.resolve(setError(t('books.mediaTooMany'))) : run(replace.mutateAsync({ id: current.id, files }))),
    remove: () => run(remove.mutateAsync(current.id)),
  };
}

export function ExerciseMedia(props: ExerciseMediaProps) {
  const { t } = useTranslation();
  const { media } = props;
  return (
    <div className="flex flex-col gap-2">
      {media.urls.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {media.urls.map((url, index) => (
            <img key={url} src={url} alt={t('books.exerciseImage', { n: index + 1 })} className="max-h-48 max-w-full rounded-lg border object-contain" />
          ))}
        </div>
      )}
      {media.canEdit && (
        <div className="flex flex-wrap items-center gap-2">
          <Button asChild variant="outline" size="sm" aria-disabled={media.pending}>
            <label className="cursor-pointer">
              {t('books.replaceFile')}
              <input
                type="file"
                multiple
                accept="image/png,image/jpeg,image/webp"
                disabled={media.pending}
                className="sr-only"
                onChange={(event) => {
                  const files = Array.from(event.target.files ?? []);
                  event.target.value = '';
                  if (files.length > 0) {
                    void media.replace(files);
                  }
                }}
              />
            </label>
          </Button>
          {media.urls.length > 0 && (
            <Button type="button" variant="ghost" size="sm" className="text-bad-fg" disabled={media.pending} onClick={() => void media.remove()}>
              {t('books.removeImages')}
            </Button>
          )}
        </div>
      )}
      {media.error && (
        <p role="alert" className="text-sm text-bad-fg">
          {media.error}
        </p>
      )}
    </div>
  );
}

export interface ExerciseMediaState {
  id: string;
  urls: string[];
  error: string | null;
  pending: boolean;
  canEdit: boolean;
  replace: (files: File[]) => Promise<void>;
  remove: () => Promise<void>;
}

export interface ExerciseMediaProps {
  media: ExerciseMediaState;
}

interface CurrentMedia {
  id: string;
  urls: string[];
}
