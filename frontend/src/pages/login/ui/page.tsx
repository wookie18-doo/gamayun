import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { LoginForm } from '@/features/auth';
import { useTranslation } from '@/shared/i18n';
import { AuthLayout } from '@/widgets/auth-layout';

export function LoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = params.get('next');
  const target = next && next.startsWith('/') && !next.startsWith('//') ? next : '/week';
  return (
    <AuthLayout
      title={t('auth.loginTitle')}
      subtitle={t('auth.loginSubtitle')}
      footer={
        <>
          {t('auth.noAccount')}{' '}
          <Link to="/register" className="text-accent-fg hover:underline">
            {t('auth.register')}
          </Link>
        </>
      }
    >
      <LoginForm onSuccess={() => navigate(target, { replace: true })} />
    </AuthLayout>
  );
}
