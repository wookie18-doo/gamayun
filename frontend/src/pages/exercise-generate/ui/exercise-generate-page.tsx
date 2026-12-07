import { can, useMe } from '@/entities/session';
import { useTranslation } from '@/shared/i18n';
import { EmptyState, LoadingBlock } from '@/shared/ui';
import { ExerciseGenerator } from '@/widgets/exercise-generator';

export function ExerciseGeneratePage() {
  const { t } = useTranslation();
  const me = useMe();
  const allowed = can(me.data?.role, 'content:manage');
  return (
    <>
      <header className="flex flex-col gap-1.5">
        <h1 className="text-[28px] font-bold tracking-tight">{t('generate.title')}</h1>
        <p className="text-sm text-muted-foreground">{t('generate.subtitle')}</p>
      </header>
      {me.isLoading && <LoadingBlock />}
      {me.data && !allowed && <EmptyState title={t('errors.forbidden')} />}
      {allowed && <ExerciseGenerator />}
    </>
  );
}
