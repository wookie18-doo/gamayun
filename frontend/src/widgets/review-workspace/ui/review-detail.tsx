import { useState } from 'react';
import { ExerciseCard } from '@/entities/exercise';
import { subjectMeta } from '@/entities/subject';
import { VerdictPanel } from '@/features/review-verdict';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { Card } from '@/shared/ui';

export function ReviewDetail(props: ReviewDetailProps) {
  const { t } = useTranslation();
  const { item } = props;
  const ai = item.ai;
  const details = Object.entries(ai?.details ?? {}).filter(([, value]) => typeof value === 'string' || typeof value === 'number');
  return (
    <Card role="region" aria-label={t('review.detail')} className="gap-0 overflow-hidden py-0">
      <div className="flex flex-col gap-2 px-5 py-4">
        <h2 className="text-lg font-semibold">
          {subjectMeta(item.subject_code).label} · {props.taskTypeName}
        </h2>
        <p className="text-sm text-muted-foreground">{item.child_name}</p>
      </div>
      {item.kind === 'voice' ? (
        <div className="flex flex-col gap-2 px-5 pb-4">
          {item.file_urls.map((url) => (
            <audio key={url} controls src={url} className="w-full" />
          ))}
          {item.transcript && (
            <div className="rounded-lg bg-subtle p-3 text-sm">
              <span className="text-xs font-medium text-muted-foreground">{t('review.transcript')}</span>
              <p>{item.transcript}</p>
            </div>
          )}
        </div>
      ) : (
        <div className="grid gap-3 px-5 pb-4 sm:grid-cols-2">
          {item.file_urls.map((url, index) => (
            <Photo key={url} url={url} n={index + 1} total={item.file_urls.length} />
          ))}
        </div>
      )}
      <div className="flex flex-col gap-3 border-t px-5 py-4">
        <div>
          <span className="text-xs font-medium text-muted-foreground">{t('review.condition')}</span>
          <ExerciseCard exercise={item.exercise} showAnswer />
        </div>
        {ai ? (
          <div className="flex flex-col gap-2 rounded-lg bg-accent-soft p-3">
            <div className="flex flex-wrap items-center gap-2 text-sm font-medium">
              <span>{t('review.aiHint')}</span>
              <span className="rounded-full bg-surface px-2 py-0.5 text-xs">{t(`review.aiResult.${ai.result}`)}</span>
              {ai.confidence !== null && (
                <span className="rounded-full bg-surface px-2 py-0.5 text-xs">
                  {t('review.confidence', { value: Math.round(ai.confidence * 100) })}
                </span>
              )}
            </div>
            {ai.comment && <p className="text-sm">{ai.comment}</p>}
            {details.length > 0 && (
              <dl className="grid grid-cols-[auto_1fr] gap-x-3 text-xs text-muted-foreground">
                {details.map(([key, value]) => (
                  <div key={key} className="contents">
                    <dt>{key}</dt>
                    <dd className="font-mono">{String(value)}</dd>
                  </div>
                ))}
              </dl>
            )}
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">{t('review.noAi')}</p>
        )}
      </div>
      <VerdictPanel assignmentId={item.assignment_id} parentChecked={props.parentChecked} />
    </Card>
  );
}

function Photo(props: PhotoProps) {
  const { t } = useTranslation();
  const [failed, setFailed] = useState(false);
  if (failed) {
    return (
      <div className="flex h-40 items-center justify-center rounded-lg border border-dashed text-sm text-muted-foreground">
        {t('review.photoFailed')}
      </div>
    );
  }
  return (
    <a href={props.url} target="_blank" rel="noreferrer" aria-label={t('review.openPhoto')}>
      <img
        src={props.url}
        alt={t('review.photo', { n: props.n, total: props.total })}
        className="max-h-72 w-full rounded-lg border object-contain"
        onError={() => setFailed(true)}
      />
    </a>
  );
}

export interface ReviewDetailProps {
  item: Schema<'ReviewItemRead'>;
  taskTypeName: string;
  parentChecked: boolean;
}

interface PhotoProps {
  url: string;
  n: number;
  total: number;
}
