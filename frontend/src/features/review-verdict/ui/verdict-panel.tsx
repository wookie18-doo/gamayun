import { useState } from 'react';
import { useSetResult } from '@/entities/review';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { cn, reportError } from '@/shared/lib';
import { Button, FormField, Textarea } from '@/shared/ui';

type Grade = Schema<'ParentGrade'>;
// The parent endpoint takes only these two; the rest are set by the AI
type Result = Extract<Schema<'VerdictResult'>, 'done' | 'not_done'>;

const GRADES: Grade[] = ['excellent', 'good', 'again'];

export function VerdictPanel(props: VerdictPanelProps) {
  const { t } = useTranslation();
  const setResult = useSetResult();
  const [comment, setComment] = useState('');
  const [grade, setGrade] = useState<Grade | null>(null);

  const send = async (result: Result) => {
    const body: Schema<'ResultInput'> = { result };
    if (props.parentChecked && grade) {
      body.grade = grade;
    }
    if (comment.trim()) {
      body.comment = comment.trim();
    }
    try {
      await setResult.mutateAsync({ assignmentId: props.assignmentId, body });
      setComment('');
      setGrade(null);
    } catch (error) {
      reportError(error, t('review.failed'));
    }
  };

  const busy = setResult.isPending;
  return (
    <div className="flex flex-col gap-3 border-t px-5 py-4">
      <FormField id={`comment-${props.assignmentId}`} label={t('review.comment')}>
        <Textarea id={`comment-${props.assignmentId}`} rows={3} value={comment} onChange={(event) => setComment(event.target.value)} />
      </FormField>
      {props.parentChecked && (
        <div className="flex flex-col gap-1.5">
          <span className="text-xs font-medium text-muted-foreground">{t('review.grade')}</span>
          <div className="flex gap-2">
            {GRADES.map((item) => (
              <Button
                key={item}
                type="button"
                size="sm"
                variant={grade === item ? 'default' : 'outline'}
                aria-pressed={grade === item}
                className={cn(grade === item && 'bg-ink text-on-ink hover:bg-ink/90')}
                onClick={() => setGrade(item)}
              >
                {t(`review.${item}`)}
              </Button>
            ))}
          </div>
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        {props.parentChecked ? (
          <>
            <Button disabled={busy} onClick={() => send('done')}>
              {t('review.done')}
            </Button>
            <Button variant="outline" disabled={busy} onClick={() => send('not_done')}>
              {t('review.notDone')}
            </Button>
          </>
        ) : (
          <>
            <Button disabled={busy} onClick={() => send('done')}>
              {t('review.correct')}
            </Button>
            <Button variant="outline" disabled={busy} onClick={() => send('not_done')}>
              {t('review.incorrect')}
            </Button>
          </>
        )}
      </div>
      <p className="text-xs text-muted-foreground">{t('review.notDoneHint')}</p>
    </div>
  );
}

export interface VerdictPanelProps {
  assignmentId: string;
  parentChecked: boolean;
}
