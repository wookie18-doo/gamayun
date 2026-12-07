import { useState } from 'react';
import { useChildren } from '@/entities/child';
import { formatInviteCode, inviteStatus, useCreateInvite, useInvites, useRevokeInvite } from '@/entities/family';
import { can, useMe } from '@/entities/session';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { cn, formatDate, publishToast, reportError } from '@/shared/lib';
import { Button, Card, FormField, NativeSelect } from '@/shared/ui';

export function InvitesPanel() {
  const { t } = useTranslation();
  const me = useMe();
  const children = useChildren();
  const invites = useInvites();
  const create = useCreateInvite();
  const revoke = useRevokeInvite();
  const [role, setRole] = useState<'child' | 'parent'>('child');
  const [childId, setChildId] = useState('');
  const [created, setCreated] = useState<Schema<'InviteCreatedRead'> | null>(null);
  const canParent = can(me.data?.role, 'invite:parent');
  const canChild = can(me.data?.role, 'invite:child');
  const fail = (error: unknown) => reportError(error, t('family.failed'));
  const childName = (id: string | null) => children.data?.find((item) => item.id === id)?.first_name;

  const submit = async () => {
    try {
      const body: Schema<'InviteCreate'> = role === 'child' ? { role, child_user_id: childId } : { role };
      setCreated(await create.mutateAsync(body));
    } catch (error) {
      fail(error);
    }
  };

  const copy = async (text: string) => {
    await navigator.clipboard?.writeText(text);
    publishToast({ kind: 'success', message: t('family.linkCopied') });
  };

  return (
    <div className="grid gap-4 xl:grid-cols-2">
      {(canParent || canChild) && (
        <Card role="region" aria-label={t('family.newInvite')} className="gap-4 p-5">
          <h2 className="text-base font-semibold">{t('family.newInvite')}</h2>
          <div className="flex flex-col gap-1.5">
            <span className="text-xs font-medium text-muted-foreground">{t('family.inviteRole')}</span>
            <div className="flex gap-1.5">
              <Button size="sm" variant={role === 'child' ? 'default' : 'outline'} aria-pressed={role === 'child'} onClick={() => setRole('child')}>
                {t('family.inviteChild')}
              </Button>
              <Button
                size="sm"
                variant={role === 'parent' ? 'default' : 'outline'}
                aria-pressed={role === 'parent'}
                disabled={!canParent}
                onClick={() => setRole('parent')}
              >
                {t('family.inviteParent')}
              </Button>
            </div>
          </div>
          {role === 'child' && (
            <FormField id="invite-child" label={t('family.inviteProfile')}>
              <NativeSelect id="invite-child" className="w-full" value={childId} onChange={(event) => setChildId(event.target.value)}>
                <option value="">{children.data?.length ? '—' : t('family.noChildrenForInvite')}</option>
                {children.data?.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.first_name} {item.last_name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
          )}
          <Button onClick={submit} disabled={create.isPending || (role === 'child' && !childId)}>
            {t('family.createInvite')}
          </Button>
          {created && (
            <div className="flex flex-wrap items-center gap-4 rounded-lg bg-subtle p-4">
              <img alt={t('family.qrAlt')} src={`data:image/png;base64,${created.qr_png_base64}`} className="size-32 rounded bg-white p-1" />
              <div className="flex min-w-0 flex-col gap-1.5">
                <span className="text-xs font-medium text-muted-foreground">{t('family.codeForBot')}</span>
                <span className="font-mono text-2xl font-semibold tracking-wider">{formatInviteCode(created.code)}</span>
                <span className="text-xs text-muted-foreground">{t('family.onceHint')}</span>
                <span className="break-all font-mono text-xs">{created.deep_link}</span>
                <Button size="sm" variant="outline" className="self-start" onClick={() => copy(created.deep_link)}>
                  {t('family.copyLink')}
                </Button>
              </div>
            </div>
          )}
        </Card>
      )}
      <Card role="region" aria-label={t('family.invites')} className="gap-3 p-5">
        <h2 className="text-base font-semibold">{t('family.invites')}</h2>
        {invites.data?.length === 0 && <p className="text-sm text-muted-foreground">{t('family.noInvites')}</p>}
        {invites.data?.map((invite) => {
          const status = inviteStatus(invite);
          return (
            <div key={invite.id} className="flex flex-wrap items-center gap-3 border-t border-subtle pt-3 first:border-t-0 first:pt-0">
              <span className="flex min-w-0 flex-1 flex-col text-sm">
                <span className="font-medium">
                  {invite.role === 'child' ? `${t('family.inviteFor')} · ${childName(invite.target_user_id) ?? ''}` : t('family.inviteForParent')}
                </span>
                <span className="text-xs text-muted-foreground">
                  {invite.used_at ? t('family.usedAt', { when: formatDate(invite.used_at) }) : t('family.expires', { when: formatDate(invite.expires_at) })}
                </span>
              </span>
              <span
                className={cn(
                  'rounded-full px-2.5 py-0.5 text-xs font-medium',
                  status === 'active' ? 'bg-ok-soft text-ok-fg' : 'bg-subtle text-muted-foreground',
                )}
              >
                {t(`family.inviteStatus.${status}`)}
              </span>
              {status === 'active' && (
                <Button size="sm" variant="outline" onClick={() => revoke.mutateAsync(invite.id).catch(fail)}>
                  {t('family.revoke')}
                </Button>
              )}
            </div>
          );
        })}
      </Card>
    </div>
  );
}
