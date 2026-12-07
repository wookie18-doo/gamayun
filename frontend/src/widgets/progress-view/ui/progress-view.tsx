import { subjectMeta } from '@/entities/subject';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { formatWeekRange } from '@/shared/lib';
import { Card } from '@/shared/ui';
import { accuracyPercent, groupLevels, sortErrorTopics } from '../lib/progress-math';

export function WeekTotals(props: WeekTotalsProps) {
  const { t } = useTranslation();
  const { week } = props;
  if (!week) {
    return (
      <Card className="gap-1 p-5">
        <p className="font-medium">{t('progress.noWeek')}</p>
        <p className="text-sm text-muted-foreground">{t('progress.noWeekHint')}</p>
      </Card>
    );
  }
  return (
    <section aria-label={t('progress.totals')} className="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-3">
      <Stat label={t('progress.done')} value={String(week.done)} suffix={t('progress.of', { total: week.total })} />
      <Stat label={t('progress.carried')} value={String(week.carried)} />
      <Stat label={t('progress.notDone')} value={String(week.not_done)} />
      <Stat label={t('progress.checking')} value={String(week.checking)} />
      <Stat label={t('progress.toDo')} value={String(week.to_do)} />
    </section>
  );
}

export function TopicLevels(props: TopicLevelsProps) {
  const { t } = useTranslation();
  const groups = groupLevels(props.levels);
  return (
    <Card role="region" aria-label={t('progress.levels')} className="gap-3 p-5">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold">{t('progress.levels')}</h2>
        <span className="text-xs text-muted-foreground">{t('progress.levelsHint')}</span>
      </div>
      {groups.size === 0 && <p className="text-sm text-muted-foreground">{t('progress.noLevels')}</p>}
      {[...groups.entries()].map(([code, levels]) => {
        const meta = subjectMeta(code);
        return (
          <div key={code} className="flex flex-col gap-2">
            <span className="text-xs font-medium text-muted-foreground">{meta.label}</span>
            <ul className="flex flex-col gap-2">
              {levels.map((level) => {
                const percent = accuracyPercent(level);
                return (
                  <li key={`${code}-${level.topic_code}`} className="grid grid-cols-[minmax(120px,1fr)_2fr_auto_auto] items-center gap-3 text-sm">
                    <span>{level.topic_name}</span>
                    <div
                      role="meter"
                      aria-valuemin={1}
                      aria-valuemax={10}
                      aria-valuenow={level.level}
                      aria-label={t('progress.levelOf', { level: level.level })}
                      className="h-2 overflow-hidden rounded-full bg-subtle"
                    >
                      <div className={`h-full rounded-full ${meta.dotClass}`} style={{ width: `${Math.min(level.level, 10) * 10}%` }} />
                    </div>
                    <span className="w-6 text-right font-mono font-semibold">{level.level}</span>
                    <span className="w-24 text-right text-xs text-muted-foreground">
                      {percent === null ? t('progress.noAttempts') : t('progress.accuracy', { percent })}
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </Card>
  );
}

export function WeeksChart(props: WeeksChartProps) {
  const { t } = useTranslation();
  const weeks = [...props.weeks].sort((a, b) => a.starts_on.localeCompare(b.starts_on)).slice(-8);
  const max = Math.max(1, ...weeks.map((week) => week.total));
  return (
    <Card role="region" aria-label={t('progress.byWeek')} className="gap-3 p-5">
      <h2 className="text-base font-semibold">{t('progress.byWeek')}</h2>
      {weeks.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('progress.noWeeks')}</p>
      ) : (
        <>
          <div role="img" aria-label={t('progress.byWeekLabel')} className="flex h-40 items-end gap-3">
            {weeks.map((week) => (
              <div key={week.id} data-week={week.starts_on} className="flex h-full flex-1 flex-col justify-end gap-0.5">
                <div
                  className="flex flex-col-reverse justify-start overflow-hidden rounded-md bg-subtle"
                  style={{ height: `${(week.total / max) * 100}%` }}
                >
                  {SEGMENTS.map((segment) => (
                    <div
                      key={segment.key}
                      data-segment={segment.key}
                      data-count={week[segment.key]}
                      className={segment.className}
                      style={{ height: `${week.total > 0 ? (week[segment.key] / week.total) * 100 : 0}%` }}
                    />
                  ))}
                </div>
              </div>
            ))}
          </div>
          <div className="flex gap-3 text-xs text-muted-foreground">
            {weeks.map((week) => (
              <span key={week.id} className="flex-1 text-center">
                {formatWeekRange(week.starts_on).split('–')[0]}
              </span>
            ))}
          </div>
          <div className="flex gap-4 text-xs text-muted-foreground">
            {SEGMENTS.map((segment) => (
              <span key={segment.key} className="flex items-center gap-1.5">
                <span className={`size-2.5 rounded-[3px] ${segment.className}`} />
                {t(segment.legend)}
              </span>
            ))}
          </div>
        </>
      )}
    </Card>
  );
}

export function ErrorTopics(props: ErrorTopicsProps) {
  const { t } = useTranslation();
  const topics = sortErrorTopics(props.topics);
  return (
    <Card role="region" aria-label={t('progress.errors')} className="gap-3 p-5">
      <h2 className="text-base font-semibold">{t('progress.errors')}</h2>
      {topics.length === 0 && <p className="text-sm text-muted-foreground">{t('progress.noErrors')}</p>}
      <ul className="flex flex-col gap-3">
        {topics.map((topic) => (
          <li key={`${topic.subject_code}-${topic.topic_code}`} className="flex items-center gap-3 text-sm">
            <span className="rounded-full bg-bad-soft px-2.5 py-0.5 text-xs font-medium text-bad-fg">{t('progress.errorCount', { count: topic.errors })}</span>
            <span className="flex flex-col">
              <span className="font-medium">{topic.topic_name}</span>
              <span className="text-xs text-muted-foreground">{subjectMeta(topic.subject_code).label}</span>
            </span>
          </li>
        ))}
      </ul>
      {topics.length > 0 && <p className="text-xs text-muted-foreground">{t('progress.errorsHint')}</p>}
    </Card>
  );
}

function Stat(props: StatProps) {
  return (
    <Card className="gap-1.5 p-4">
      <span className="text-xs font-medium text-muted-foreground">{props.label}</span>
      <span className="flex items-baseline gap-1.5">
        <span className="text-[28px] font-bold">{props.value}</span>
        {props.suffix && <span className="text-sm text-muted-foreground">{props.suffix}</span>}
      </span>
    </Card>
  );
}

export interface WeekTotalsProps {
  week: Schema<'WeekProgressDTO'> | null;
}

export interface TopicLevelsProps {
  levels: Schema<'TopicLevelDTO'>[];
}

export interface WeeksChartProps {
  weeks: Schema<'WeekSummaryDTO'>[];
}

export interface ErrorTopicsProps {
  topics: Schema<'ErrorTopicDTO'>[];
}

interface StatProps {
  label: string;
  value: string;
  suffix?: string;
}

const SEGMENTS = [
  { key: 'done', className: 'bg-ok-line', legend: 'progress.legendDone' },
  { key: 'carried', className: 'bg-warn-fg', legend: 'progress.legendCarried' },
  { key: 'not_done', className: 'bg-bad', legend: 'progress.legendNotDone' },
] as const;
