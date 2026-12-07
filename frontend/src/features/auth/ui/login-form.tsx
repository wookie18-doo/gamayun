import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link } from 'react-router-dom';
import { z } from 'zod';
import { useAuth } from '@/entities/session';
import { errorMessage } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { Button, FormField, Input } from '@/shared/ui';

export function LoginForm(props: LoginFormProps) {
  const { t } = useTranslation();
  const { login } = useAuth();
  const [serverError, setServerError] = useState<string | null>(null);
  const schema = z.object({
    email: z.string().email(t('auth.invalidEmail')),
    password: z.string().min(1, t('auth.required')),
  });
  const form = useForm<LoginValues>({ resolver: zodResolver(schema), defaultValues: { email: '', password: '' } });
  const { errors, isSubmitting } = form.formState;

  const submit = form.handleSubmit(async (values) => {
    setServerError(null);
    try {
      await login(values);
      props.onSuccess();
    } catch (error) {
      setServerError(errorMessage(error, t('auth.wrongCredentials')));
    }
  });

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
      <FormField id="login-email" label={t('auth.email')} error={errors.email?.message}>
        <Input id="login-email" type="email" autoComplete="email" {...form.register('email')} />
      </FormField>
      <FormField id="login-password" label={t('auth.password')} error={errors.password?.message}>
        <Input id="login-password" type="password" autoComplete="current-password" {...form.register('password')} />
      </FormField>
      {serverError && (
        <p role="alert" className="rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad-fg">
          {serverError}
        </p>
      )}
      <Button type="submit" disabled={isSubmitting}>
        {isSubmitting ? t('auth.loggingIn') : t('auth.login')}
      </Button>
      <Link to="/forgot-password" className="text-center text-sm text-accent-fg hover:underline">
        {t('auth.forgot')}
      </Link>
    </form>
  );
}

export interface LoginFormProps {
  onSuccess: () => void;
}

interface LoginValues {
  email: string;
  password: string;
}
