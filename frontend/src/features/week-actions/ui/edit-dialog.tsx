import { useState } from 'react';
import { textKeyOf } from '@/entities/exercise';
import { useUpdateAssignment } from '@/entities/week';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { reportError } from '@/shared/lib';
import { Button, Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, FormField, Input, Textarea } from '@/shared/ui';

export function EditDialog(props: EditDialogProps) {
  const { t } = useTranslation();
  const update = useUpdateAssignment();
  const { exercise } = props.assignment;
  const key = textKeyOf(exercise.body);
  const [text, setText] = useState(String(exercise.body[key] ?? ''));
  const [answer, setAnswer] = useState(typeof exercise.answer?.text === 'string' ? exercise.answer.text : '');
  const [level, setLevel] = useState(String(exercise.level));

  const submit = async () => {
    const patch: Schema<'app__services__dto__exercise__ExerciseUpdate'> = {
      body: { ...exercise.body, [key]: text },
      level: Number(level),
    };
    if (answer.trim()) {
      patch.answer = { ...(exercise.answer ?? {}), text: answer.trim() };
    }
    try {
      await update.mutateAsync({ id: props.assignment.id, body: { exercise: patch } });
      props.onClose();
    } catch (error) {
      reportError(error, t('week.failed'));
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('week.editTitle')}</DialogTitle>
        </DialogHeader>
        <div className="flex flex-col gap-4">
          <FormField id="edit-text" label={t('week.editText')}>
            <Textarea id="edit-text" rows={4} value={text} onChange={(event) => setText(event.target.value)} />
          </FormField>
          <div className="grid grid-cols-2 gap-3">
            <FormField id="edit-answer" label={t('week.editAnswer')}>
              <Input id="edit-answer" value={answer} onChange={(event) => setAnswer(event.target.value)} />
            </FormField>
            <FormField id="edit-level" label={t('week.editLevel')}>
              <Input id="edit-level" type="number" min={1} value={level} onChange={(event) => setLevel(event.target.value)} />
            </FormField>
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={props.onClose}>
            {t('common.cancel')}
          </Button>
          <Button onClick={submit} disabled={update.isPending || !text.trim()}>
            {t('common.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export interface EditDialogProps {
  assignment: Schema<'AssignmentRead'>;
  onClose: () => void;
}
