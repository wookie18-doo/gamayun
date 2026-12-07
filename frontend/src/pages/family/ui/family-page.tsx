import { useState } from 'react';
import { can, useMe } from '@/entities/session';
import { AddChildDialog } from '@/features/add-child';
import { useTranslation } from '@/shared/i18n';
import { Button } from '@/shared/ui';
import { FamilyMembers } from '@/widgets/family-members';
import { FamilyTitle, MyNotifications } from '@/widgets/family-settings';
import { InvitesPanel } from '@/widgets/invites-panel';

export function FamilyPage() {
  const { t } = useTranslation();
  const me = useMe();
  const [adding, setAdding] = useState(false);
  return (
    <>
      <FamilyTitle
        actions={
          can(me.data?.role, 'child:manage') && (
            <Button variant="outline" onClick={() => setAdding(true)}>
              {t('family.addChild')}
            </Button>
          )
        }
      />
      <FamilyMembers />
      <InvitesPanel />
      <MyNotifications />
      {adding && <AddChildDialog onClose={() => setAdding(false)} />}
    </>
  );
}
