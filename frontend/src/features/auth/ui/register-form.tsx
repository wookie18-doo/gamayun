import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { useAuth } from '@/entities/session';
import { errorMessage } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { Button, FormField, Input } from '@/shared/ui';

export function RegisterForm(props: RegisterFormProps) {
  const { t } = useTranslation();
  const { register: registerUser } = useAuth();
  const [serverError, setServerError] = useState<string | null>(null);
  const schema = z.object({
    first_name: z.string().trim().min(1, t('auth.required')),
    last_name: z.string().trim().min(1, t('auth.required')),
    email: z.string().email(t('auth.invalidEmail')),
    password: z.string().min(8, t('auth.passwordShort')),
    invite_code: z.string().trim().optional(),
  });
  const form = useForm<RegisterValues>({
    resolver: zodResolver(schema),
    defaultValues: { first_name: '', last_name: '', email: '', password: '', invite_code: props.inviteCode ?? '' },
  });
  const { errors, isSubmitting } = form.formState;

  const submit = form.handleSubmit(async (values) => {
    setServerError(null);
    try {
      await registerUser(values);
      props.onSuccess();
    } catch (error) {
      setServerError(errorMessage(error, t('errors.generic')));
    }
  });

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
      <div className="grid grid-cols-2 gap-3">
        <FormField id="reg-first" label={t('auth.firstName')} error={errors.first_name?.message}>
          <Input id="reg-first" autoComplete="given-name" {...form.register('first_name')} />
        </FormField>
        <FormField id="reg-last" label={t('auth.lastName')} error={errors.last_name?.message}>
          <Input id="reg-last" autoComplete="family-name" {...form.register('last_name')} />
        </FormField>
      </div>
      <FormField id="reg-email" label={t('auth.email')} error={errors.email?.message}>
        <Input id="reg-email" type="email" autoComplete="email" {...form.register('email')} />
      </FormField>
      <FormField id="reg-password" label={t('auth.password')} error={errors.password?.message}>
        <Input id="reg-password" type="password" autoComplete="new-password" {...form.register('password')} />
      </FormField>
      <FormField id="reg-code" label={t('auth.inviteCode')}>
        <Input id="reg-code" className="font-mono uppercase" autoComplete="off" {...form.register('invite_code')} />
      </FormField>
      {serverError && (
        <p role="alert" className="rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad-fg">
          {serverError}
        </p>
      )}
      <Button type="submit" disabled={isSubmitting}>
        {t('auth.createAccount')}
      </Button>
    </form>
  );
}

export interface RegisterFormProps {
  inviteCode?: string;
  onSuccess: () => void;
}

interface RegisterValues {
  first_name: string;
  last_name: string;
  email: string;
  password: string;
  invite_code?: string;
}
