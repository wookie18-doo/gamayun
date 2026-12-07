import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { useCreateChild } from '@/entities/child';
import type { Schema } from '@/shared/api';
import { errorMessage } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { publishToast } from '@/shared/lib';
import { Button, Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, FormField, Input, NativeSelect } from '@/shared/ui';

const GRADES = ['preschool', 'g1', 'g2', 'g3', 'g4', 'g5', 'g6', 'g7'];

export function AddChildDialog(props: AddChildDialogProps) {
  const { t } = useTranslation();
  const create = useCreateChild();
  const schema = z.object({
    first_name: z.string().trim().min(1, t('auth.required')),
    last_name: z.string().trim().min(1, t('auth.required')),
    grade: z.string().min(1),
  });
  const form = useForm<ChildValues>({ resolver: zodResolver(schema), defaultValues: { first_name: '', last_name: '', grade: 'g1' } });
  const { errors } = form.formState;

  const submit = form.handleSubmit(async (values) => {
    try {
      await create.mutateAsync({ ...values, grade: values.grade as Schema<'Grade'> });
      publishToast({ kind: 'success', message: t('family.childAdded') });
      props.onClose();
    } catch (error) {
      form.setError('root', { message: errorMessage(error, t('family.failed')) });
    }
  });

  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('family.addChildTitle')}</DialogTitle>
        </DialogHeader>
        <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
          <div className="grid grid-cols-2 gap-3">
            <FormField id="child-first" label={t('family.firstName')} error={errors.first_name?.message}>
              <Input id="child-first" {...form.register('first_name')} />
            </FormField>
            <FormField id="child-last" label={t('family.lastName')} error={errors.last_name?.message}>
              <Input id="child-last" {...form.register('last_name')} />
            </FormField>
          </div>
          <FormField id="child-grade-new" label={t('family.grade')}>
            <NativeSelect id="child-grade-new" className="w-full" {...form.register('grade')}>
              {GRADES.map((grade) => (
                <option key={grade} value={grade}>
                  {grade === 'preschool' ? t('week.preschool') : t('week.grade', { n: grade.slice(1) })}
                </option>
              ))}
            </NativeSelect>
          </FormField>
          {errors.root && (
            <p role="alert" className="text-sm text-bad-fg">
              {errors.root.message}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={props.onClose}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" disabled={create.isPending}>
              {t('family.addChild')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export interface AddChildDialogProps {
  onClose: () => void;
}

interface ChildValues {
  first_name: string;
  last_name: string;
  grade: string;
}
