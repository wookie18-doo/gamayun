import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { RegisterForm } from '@/features/auth';
import { useTranslation } from '@/shared/i18n';
import { AuthLayout } from '@/widgets/auth-layout';

export function RegisterPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  return (
    <AuthLayout
      title={t('auth.registerTitle')}
      subtitle={t('auth.registerSubtitle')}
      footer={
        <>
          {t('auth.haveAccount')}{' '}
          <Link to="/login" className="text-accent-fg hover:underline">
            {t('auth.login')}
          </Link>
        </>
      }
    >
      <RegisterForm inviteCode={params.get('code') ?? undefined} onSuccess={() => navigate('/week', { replace: true })} />
    </AuthLayout>
  );
}
