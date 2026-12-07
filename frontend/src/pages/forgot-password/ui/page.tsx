import { Link } from 'react-router-dom';
import { ForgotForm } from '@/features/auth';
import { useTranslation } from '@/shared/i18n';
import { AuthLayout } from '@/widgets/auth-layout';

export function ForgotPasswordPage() {
  const { t } = useTranslation();
  return (
    <AuthLayout
      title={t('auth.forgotTitle')}
      subtitle={t('auth.forgotHint')}
      footer={
        <Link to="/login" className="text-accent-fg hover:underline">
          {t('auth.backToLogin')}
        </Link>
      }
    >
      <ForgotForm />
    </AuthLayout>
  );
}
