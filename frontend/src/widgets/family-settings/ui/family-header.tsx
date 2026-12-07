import { useState } from 'react';
import { useFamily, useUpdateFamily } from '@/entities/family';
import { can, useMe } from '@/entities/session';
import { useTranslation } from '@/shared/i18n';
import { publishToast, reportError } from '@/shared/lib';
import { Button, Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, FormField, Input } from '@/shared/ui';

export function FamilyTitle(props: FamilyTitleProps) {
  const { t } = useTranslation();
  const family = useFamily();
  const me = useMe();
  const update = useUpdateFamily();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState('');
  const [timezone, setTimezone] = useState('');
  const canEdit = can(me.data?.role, 'family:manage');

  const open = () => {
    setName(family.data?.name ?? '');
    setTimezone(family.data?.timezone ?? '');
    setEditing(true);
  };
  const save = async () => {
    try {
      await update.mutateAsync({ name: name.trim(), timezone: timezone.trim() });
      publishToast({ kind: 'success', message: t('plan.saved') });
      setEditing(false);
    } catch (error) {
      reportError(error, t('family.failed'));
    }
  };

  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="flex flex-col gap-1.5">
        <h1 className="text-[28px] font-bold tracking-tight">{t('family.title', { name: family.data?.name ?? '' })}</h1>
        <p className="text-sm text-muted-foreground">
          {t('family.subtitle')} {family.data?.timezone}
        </p>
      </div>
      <div className="flex flex-wrap gap-2.5">
        {canEdit && (
          <Button variant="ghost" onClick={open}>
            {t('family.familySettings')}
          </Button>
        )}
        {props.actions}
      </div>
      {editing && (
        <Dialog open onOpenChange={(value) => !value && setEditing(false)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>{t('family.familySettings')}</DialogTitle>
            </DialogHeader>
            <FormField id="fam-name" label={t('family.familyName')}>
              <Input id="fam-name" value={name} onChange={(event) => setName(event.target.value)} />
            </FormField>
            <FormField id="fam-tz" label={t('family.timezone')}>
              <Input id="fam-tz" value={timezone} onChange={(event) => setTimezone(event.target.value)} />
            </FormField>
            <DialogFooter>
              <Button variant="outline" onClick={() => setEditing(false)}>
                {t('common.cancel')}
              </Button>
              <Button onClick={save} disabled={update.isPending || !name.trim()}>
                {t('common.save')}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </header>
  );
}

export interface FamilyTitleProps {
  actions: React.ReactNode;
}
