import { useCreateTelegramLink, useMe, useUpdateMe } from '@/entities/session';
import { useTranslation } from '@/shared/i18n';
import { publishToast, reportError } from '@/shared/lib';
import { Button, Card, Checkbox } from '@/shared/ui';

export function MyNotifications() {
  const { t } = useTranslation();
  const me = useMe();
  const update = useUpdateMe();
  const link = useCreateTelegramLink();
  const toggle = (key: 'notify_submissions' | 'notify_weekly', value: boolean) =>
    update.mutateAsync({ [key]: value }).catch((error: unknown) => reportError(error, t('family.failed')));

  if (!me.data) {
    return null;
  }
  return (
    <Card role="region" aria-label={t('family.myNotifications')} className="gap-3 p-5">
      <h2 className="text-base font-semibold">{t('family.myNotifications')}</h2>
      <label className="flex items-center gap-2 text-sm">
        <Checkbox checked={me.data.notify_submissions} onCheckedChange={(value) => toggle('notify_submissions', value === true)} />
        {t('family.notifySubmissions')}
      </label>
      <label className="flex items-center gap-2 text-sm">
        <Checkbox checked={me.data.notify_weekly} onCheckedChange={(value) => toggle('notify_weekly', value === true)} />
        {t('family.notifyWeekly')}
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant="outline"
          disabled={link.isPending}
          onClick={() => link.mutateAsync().catch((error: unknown) => reportError(error, t('family.failed')))}
        >
          {t('family.relink')}
        </Button>
        {me.data.telegram_id && <span className="text-xs text-muted-foreground">{t('family.telegramLinked')}</span>}
        {link.data && (
          <a
            href={link.data.deep_link}
            target="_blank"
            rel="noreferrer"
            className="break-all text-sm text-accent-fg hover:underline"
            onClick={() => publishToast({ kind: 'info', message: t('family.telegramLink') })}
          >
            {link.data.deep_link}
          </a>
        )}
      </div>
    </Card>
  );
}
