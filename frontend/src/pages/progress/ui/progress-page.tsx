import { useSelectedChild } from '@/entities/child';
import { useProgress } from '@/entities/progress';
import { useWeeks } from '@/entities/week';
import { useTranslation } from '@/shared/i18n';
import { ErrorState, LoadingBlock } from '@/shared/ui';
import { NoChild } from '@/widgets/empty-state';
import { ErrorTopics, TopicLevels, WeeksChart, WeekTotals } from '@/widgets/progress-view';

export function ProgressPage() {
  const { t } = useTranslation();
  const { child, isLoading: childLoading } = useSelectedChild();
  const progress = useProgress(child?.id);
  const weeks = useWeeks(child?.id);

  if (childLoading) {
    return <LoadingBlock />;
  }
  if (!child) {
    return <NoChild />;
  }
  return (
    <>
      <header className="flex flex-col gap-1.5">
        <h1 className="text-[28px] font-bold tracking-tight">{t('progress.title')}</h1>
        <p className="text-sm text-muted-foreground">{t('progress.subtitle')}</p>
      </header>
      {progress.isLoading && <LoadingBlock />}
      {progress.isError && <ErrorState onRetry={() => progress.refetch()} />}
      {progress.data && (
        <>
          <WeekTotals week={progress.data.week} />
          <div className="grid gap-4 xl:grid-cols-[3fr_2fr]">
            <TopicLevels levels={progress.data.levels} />
            <div className="flex flex-col gap-4">
              <WeeksChart weeks={weeks.data ?? []} />
              <ErrorTopics topics={progress.data.error_topics} />
            </div>
          </div>
        </>
      )}
    </>
  );
}
