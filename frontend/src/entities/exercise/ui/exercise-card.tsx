import { useTranslation } from '@/shared/i18n';
import type { Schema } from '@/shared/api';
import { cn } from '@/shared/lib';
import { answerText, exerciseText } from '../lib/exercise-text';

export function ExerciseCard(props: ExerciseCardProps) {
  const { t } = useTranslation();
  const { exercise, compact, showAnswer } = props;
  const answer = answerText(exercise.answer);
  return (
    <div className="flex flex-col gap-2">
      <p className={cn('whitespace-pre-line text-ink', compact ? 'text-sm' : 'text-[15px]')}>{exerciseText(exercise.body)}</p>
      {exercise.media_urls.map((url) => (
        <img key={url} src={url} alt="" className="max-h-48 rounded-lg border" />
      ))}
      {showAnswer && answer && (
        <p className="text-sm text-muted-foreground">
          {t('exercise.answer')}: <span className="font-mono text-ink-2">{answer}</span>
        </p>
      )}
      {showAnswer && exercise.hints.length > 0 && (
        <p className="text-sm text-muted-foreground">
          {t('exercise.hints')}: {exercise.hints.join(' · ')}
        </p>
      )}
    </div>
  );
}

export interface ExerciseCardProps {
  exercise: Schema<'ExerciseRead'>;
  compact?: boolean;
  showAnswer?: boolean;
}
