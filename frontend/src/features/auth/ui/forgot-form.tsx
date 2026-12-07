import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import type { FormEvent } from 'react';
import { api, errorMessage } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { Button, FormField, Input } from '@/shared/ui';

export function ForgotForm() {
  const { t } = useTranslation();
  const [email, setEmail] = useState('');
  const mutation = useMutation({
    mutationFn: () => api.request<void>('POST', '/v1/auth/forgot-password', { body: { email }, anonymous: true }),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate();
  };

  if (mutation.isSuccess) {
    return <p className="rounded-lg bg-ok-soft px-3 py-2 text-sm text-ok-fg">{t('auth.forgotSent')}</p>;
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <FormField id="forgot-email" label={t('auth.email')}>
        <Input id="forgot-email" type="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
      </FormField>
      {mutation.isError && (
        <p role="alert" className="text-sm text-bad-fg">
          {errorMessage(mutation.error, t('errors.generic'))}
        </p>
      )}
      <Button type="submit" disabled={mutation.isPending}>
        {t('auth.sendLink')}
      </Button>
    </form>
  );
}
