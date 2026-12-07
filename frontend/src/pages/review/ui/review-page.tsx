import { useSelectedChild } from '@/entities/child';
import { useReviewQueue } from '@/entities/review';
import { ConfirmAiButton } from '@/features/review-verdict';
import { useTranslation } from '@/shared/i18n';
import { EmptyState, ErrorState, LoadingBlock } from '@/shared/ui';
import { NoChild } from '@/widgets/empty-state';
import { ReviewWorkspace } from '@/widgets/review-workspace';

export function ReviewPage() {
  const { t } = useTranslation();
  const { child, isLoading: childLoading } = useSelectedChild();
  const queue = useReviewQueue(child?.id);
  const items = queue.data ?? [];

  if (childLoading) {
    return <LoadingBlock />;
  }
  if (!child) {
    return <NoChild />;
  }
  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <h1 className="text-[28px] font-bold tracking-tight">{t('review.title')}</h1>
          {items.length > 0 && (
            <p className="text-sm text-muted-foreground">
              {t('review.waiting', { count: items.length })} {t('review.waitingHint')}
            </p>
          )}
        </div>
        {items.length > 0 && <ConfirmAiButton items={items} />}
      </header>
      {queue.isLoading && <LoadingBlock />}
      {queue.isError && <ErrorState onRetry={() => queue.refetch()} />}
      {queue.isSuccess && items.length === 0 && <EmptyState title={t('review.empty')} hint={t('review.emptyHint')} />}
      {items.length > 0 && <ReviewWorkspace items={items} />}
    </>
  );
}
