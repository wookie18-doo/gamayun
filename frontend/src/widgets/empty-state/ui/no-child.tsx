import { Link } from 'react-router-dom';
import { useTranslation } from '@/shared/i18n';
import { Button, EmptyState } from '@/shared/ui';

export function NoChild() {
  const { t } = useTranslation();
  return (
    <EmptyState
      title={t('noChild.title')}
      hint={t('noChild.hint')}
      action={
        <Button asChild>
          <Link to="/family">{t('noChild.action')}</Link>
        </Button>
      }
    />
  );
}
