import { useRemoveAssignment } from '@/entities/week';
import { useTranslation } from '@/shared/i18n';
import { reportError } from '@/shared/lib';
import { ConfirmDialog } from '@/shared/ui';

export function RemoveDialog(props: RemoveDialogProps) {
  const { t } = useTranslation();
  const remove = useRemoveAssignment();
  const confirm = async () => {
    try {
      await remove.mutateAsync(props.assignmentId);
      props.onClose();
    } catch (error) {
      reportError(error, t('week.failed'));
      props.onClose();
    }
  };
  return (
    <ConfirmDialog
      open
      destructive
      title={t('week.removeConfirm')}
      confirmLabel={t('week.remove')}
      pending={remove.isPending}
      onConfirm={confirm}
      onCancel={props.onClose}
    />
  );
}

export interface RemoveDialogProps {
  assignmentId: string;
  onClose: () => void;
}
