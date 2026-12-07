import { useState } from 'react';
import { useApproveWeek } from '@/entities/week';
import { useTranslation } from '@/shared/i18n';
import { reportError } from '@/shared/lib';
import { Button, Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, FormField, Input } from '@/shared/ui';

export function ApproveDialog(props: ApproveDialogProps) {
  const { t } = useTranslation();
  const approve = useApproveWeek();
  const [later, setLater] = useState(false);
  const [sendAt, setSendAt] = useState('');

  const submit = async () => {
    const iso = later && sendAt ? new Date(sendAt).toISOString() : null;
    try {
      await approve.mutateAsync({ id: props.weekId, send_at: iso });
      props.onClose();
    } catch (error) {
      reportError(error, t('week.failed'));
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('week.approveTitle')}</DialogTitle>
        </DialogHeader>
        <div className="flex flex-col gap-3">
          <label className="flex items-center gap-2 text-sm">
            <input type="radio" name="send-mode" checked={!later} onChange={() => setLater(false)} />
            {t('week.sendNow')}
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="radio" name="send-mode" checked={later} onChange={() => setLater(true)} />
            {t('week.sendLater')}
          </label>
          {later && (
            <FormField id="send-at" label={t('week.sendAt')}>
              <Input id="send-at" type="datetime-local" value={sendAt} onChange={(event) => setSendAt(event.target.value)} />
            </FormField>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={props.onClose}>
            {t('common.cancel')}
          </Button>
          <Button onClick={submit} disabled={approve.isPending || (later && !sendAt)}>
            {t('week.approve')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export interface ApproveDialogProps {
  weekId: string;
  onClose: () => void;
}
