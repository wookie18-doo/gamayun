import { useState } from 'react';
import { ExerciseCard, useExercises } from '@/entities/exercise';
import { useAddAssignment } from '@/entities/week';
import { useTranslation } from '@/shared/i18n';
import { reportError } from '@/shared/lib';
import { Button, Dialog, DialogContent, DialogHeader, DialogTitle, Input, LoadingBlock, ScrollArea } from '@/shared/ui';

export function AddFromBaseDialog(props: AddFromBaseDialogProps) {
  const { t } = useTranslation();
  const [query, setQuery] = useState('');
  const exercises = useExercises({ status: 'approved', q: query || undefined, limit: 30 });
  const add = useAddAssignment();

  const addExercise = async (exerciseId: string) => {
    try {
      await add.mutateAsync({ weekId: props.weekId, exerciseId });
      props.onClose();
    } catch (error) {
      reportError(error, t('week.failed'));
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t('week.pickExercise')}</DialogTitle>
        </DialogHeader>
        <Input aria-label={t('week.searchBase')} placeholder={t('week.searchBase')} value={query} onChange={(event) => setQuery(event.target.value)} />
        <ScrollArea className="h-80">
          {exercises.isLoading && <LoadingBlock rows={3} />}
          {exercises.data?.length === 0 && <p className="p-4 text-sm text-muted-foreground">{t('week.nothingFound')}</p>}
          <ul className="flex flex-col gap-2 pr-3">
            {exercises.data?.map((exercise) => (
              <li key={exercise.id} className="flex items-start gap-3 rounded-lg border p-3">
                <div className="min-w-0 flex-1">
                  <ExerciseCard exercise={exercise} compact />
                </div>
                <Button size="sm" onClick={() => addExercise(exercise.id)} disabled={add.isPending}>
                  {t('week.add')}
                </Button>
              </li>
            ))}
          </ul>
        </ScrollArea>
      </DialogContent>
    </Dialog>
  );
}

export interface AddFromBaseDialogProps {
  weekId: string;
  onClose: () => void;
}
