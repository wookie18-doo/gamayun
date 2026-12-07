import { useState } from 'react';
import { can, useMe } from '@/entities/session';
import { useDeleteFamilyUser, useFamilyUsers, useUpdateFamilyUser } from '@/entities/family';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { childCaption, reportError } from '@/shared/lib';
import { Button, Card, ConfirmDialog, ErrorState, LoadingBlock, NativeSelect } from '@/shared/ui';

export function FamilyMembers() {
  const { t } = useTranslation();
  const users = useFamilyUsers();
  const me = useMe();
  const update = useUpdateFamilyUser();
  const remove = useDeleteFamilyUser();
  const [removing, setRemoving] = useState<Schema<'FamilyUserRead'> | null>(null);
  const canManage = can(me.data?.role, 'member:manage');
  const fail = (error: unknown) => reportError(error, t('family.failed'));

  return (
    <Card role="region" aria-label={t('family.members')} className="gap-4 p-5">
      <h2 className="text-base font-semibold">{t('family.members')}</h2>
      {users.isLoading && <LoadingBlock rows={2} />}
      {users.isError && <ErrorState onRetry={() => users.refetch()} />}
      <ul className="flex flex-col">
        {users.data?.map((user) => {
          const name = `${user.first_name} ${user.last_name}`;
          const self = user.id === me.data?.id;
          return (
            <li key={user.id} className="flex flex-wrap items-center gap-3 border-t border-subtle py-3 first:border-t-0">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-accent-soft text-sm font-semibold text-accent-fg">
                {`${user.first_name[0] ?? ''}${user.last_name[0] ?? ''}`.toUpperCase()}
              </span>
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="font-semibold">{name}</span>
                <span className="flex gap-2 text-xs text-muted-foreground">
                  <span>{user.username}</span>
                  {user.profile && <span>{childCaption(user.profile)}</span>}
                </span>
              </span>
              {canManage && !self && user.role !== 'owner' ? (
                <NativeSelect
                  aria-label={t('family.roleOf', { name })}
                  value={user.role}
                  onChange={(event) => update.mutateAsync({ id: user.id, body: { role: event.target.value as Schema<'Role'> } }).catch(fail)}
                >
                  <option value="parent">{t('roles.parent')}</option>
                  <option value="child">{t('roles.child')}</option>
                </NativeSelect>
              ) : (
                <span className="rounded-full bg-subtle px-2.5 py-0.5 text-xs font-medium">{t(`roles.${user.role}`)}</span>
              )}
              <span className={user.telegram_linked ? 'text-xs text-ok-fg' : 'text-xs text-muted-foreground'}>
                {user.telegram_linked ? t('family.telegramLinked') : t('family.telegramNotLinked')}
              </span>
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${user.is_active ? 'bg-ok-soft text-ok-fg' : 'bg-subtle text-muted-foreground'}`}
              >
                {user.is_active ? t('family.active') : t('family.inactive')}
              </span>
              {canManage && !self && user.role !== 'owner' && (
                <span className="flex gap-1.5">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => update.mutateAsync({ id: user.id, body: { is_active: !user.is_active } }).catch(fail)}
                  >
                    {user.is_active ? t('family.deactivate') : t('family.activate')}
                  </Button>
                  <Button size="sm" variant="ghost" className="text-bad-fg" onClick={() => setRemoving(user)}>
                    {t('family.remove')}
                  </Button>
                </span>
              )}
            </li>
          );
        })}
      </ul>
      <ConfirmDialog
        open={removing !== null}
        destructive
        title={t('family.removeConfirm', { name: removing ? `${removing.first_name} ${removing.last_name}` : '' })}
        description={t('family.removeHint')}
        confirmLabel={t('family.remove')}
        pending={remove.isPending}
        onCancel={() => setRemoving(null)}
        onConfirm={() => {
          if (removing) {
            remove.mutateAsync(removing.id).catch(fail).finally(() => setRemoving(null));
          }
        }}
      />
    </Card>
  );
}
