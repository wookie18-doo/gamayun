import { Link } from 'react-router-dom';
import { useTranslation } from '@/shared/i18n';
import { Button } from '@/shared/ui';

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 p-8 text-center">
      <h1 className="text-2xl font-bold">{t('errors.notFound')}</h1>
      <p className="text-muted-foreground">{t('errors.notFoundHint')}</p>
      <Button asChild>
        <Link to="/week">{t('errors.backToWeek')}</Link>
      </Button>
    </div>
  );
}
