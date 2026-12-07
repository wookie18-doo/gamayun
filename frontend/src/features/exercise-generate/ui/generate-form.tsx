import { zodResolver } from '@hookform/resolvers/zod';
import { useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { useSelectedChild } from '@/entities/child';
import { useSubjects } from '@/entities/subject';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { Button, FormField, NativeSelect, Textarea, Input } from '@/shared/ui';

const GRADES = ['preschool', 'g1', 'g2', 'g3', 'g4', 'g5', 'g6', 'g7'];
const LANGUAGES = ['ru', 'sl', 'en'];
const SUPPORTED_SUBJECTS = ['math', 'spelling', 'retelling'];
const UNSUPPORTED_TASK_TYPES = ['partition', 'geometry'];
const PROMPT_MAX = 4000;

export function GenerateForm(props: GenerateFormProps) {
  const { t } = useTranslation();
  const subjects = useSubjects().data?.filter((item) => SUPPORTED_SUBJECTS.includes(item.code)) ?? [];
  const { child } = useSelectedChild();
  const schema = z.object({
    subject_code: z.string().min(1, t('generate.subjectPick')),
    task_type_code: z.string(),
    grade: z.string().min(1),
    language: z.string().min(1),
    track: z.string().min(1),
    level: z.number({ error: t('generate.levelRange') }).int().min(1, t('generate.levelRange')).max(10, t('generate.levelRange')),
    count: z.number({ error: t('generate.countRange') }).int().min(1, t('generate.countRange')).max(20, t('generate.countRange')),
    prompt: z.string().trim().min(1, t('generate.promptRequired')).max(PROMPT_MAX),
  });
  const form = useForm<GenerateValues>({
    resolver: zodResolver(schema),
    defaultValues: { subject_code: '', task_type_code: '', grade: 'g1', language: 'ru', track: 'regular', level: 5, count: 5, prompt: '' },
  });
  const { errors, dirtyFields } = form.formState;
  const subjectCode = form.watch('subject_code');
  const prompt = form.watch('prompt');
  const taskTypes =
    subjects.find((item) => item.code === subjectCode)?.task_types.filter((item) => !UNSUPPORTED_TASK_TYPES.includes(item.code)) ?? [];

  useEffect(() => {
    if (child?.profile) {
      if (!dirtyFields.grade) form.setValue('grade', child.profile.grade);
      if (!dirtyFields.language) form.setValue('language', child.profile.language);
    }
  }, [child?.profile?.grade, child?.profile?.language]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = form.handleSubmit((values) => {
    const request: Schema<'PromptGenerateRequest'> = {
      subject_code: values.subject_code,
      prompt: values.prompt.trim(),
      count: values.count,
      grade: values.grade as Schema<'Grade'>,
      track: values.track as Schema<'Track'>,
      level: values.level,
      language: values.language as Schema<'Language'>,
    };
    if (values.task_type_code) {
      request.task_type_code = values.task_type_code;
    }
    props.onSubmit(request);
  });

  return (
    <form onSubmit={submit} noValidate>
      <fieldset disabled={props.pending} className="flex min-w-0 flex-col gap-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <FormField id="gen-subject" label={t('generate.subject')} error={errors.subject_code?.message}>
            <NativeSelect id="gen-subject" className="w-full" {...form.register('subject_code', { onChange: () => form.setValue('task_type_code', '') })}>
              <option value="">—</option>
              {subjects.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.name}
                </option>
              ))}
            </NativeSelect>
          </FormField>
          <FormField id="gen-type" label={t('generate.taskType')}>
            <NativeSelect id="gen-type" className="w-full" {...form.register('task_type_code')}>
              <option value="">{t('generate.anyType')}</option>
              {taskTypes.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.name}
                </option>
              ))}
            </NativeSelect>
          </FormField>
          <FormField id="gen-grade" label={t('generate.grade')}>
            <NativeSelect id="gen-grade" className="w-full" {...form.register('grade')}>
              {GRADES.map((grade) => (
                <option key={grade} value={grade}>
                  {grade === 'preschool' ? t('week.preschool') : t('week.grade', { n: grade.slice(1) })}
                </option>
              ))}
            </NativeSelect>
          </FormField>
          <FormField id="gen-language" label={t('generate.language')}>
            <NativeSelect id="gen-language" className="w-full" {...form.register('language')}>
              {LANGUAGES.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </NativeSelect>
          </FormField>
          <FormField id="gen-track" label={t('generate.track')}>
            <NativeSelect id="gen-track" className="w-full" {...form.register('track')}>
              <option value="regular">{t('week.regular')}</option>
              <option value="olympiad">{t('week.olympiad')}</option>
            </NativeSelect>
          </FormField>
          <div className="grid grid-cols-2 gap-3">
            <FormField id="gen-level" label={t('generate.level')} error={errors.level?.message}>
              <Input id="gen-level" type="number" {...form.register('level', { valueAsNumber: true })} />
            </FormField>
            <FormField id="gen-count" label={t('generate.count')} error={errors.count?.message}>
              <Input id="gen-count" type="number" {...form.register('count', { valueAsNumber: true })} />
            </FormField>
          </div>
        </div>
        <FormField id="gen-prompt" label={t('generate.prompt')} error={errors.prompt?.message}>
          <Textarea id="gen-prompt" rows={4} maxLength={PROMPT_MAX} placeholder={t('generate.promptPlaceholder')} {...form.register('prompt')} />
          <span className="self-end text-xs text-muted-foreground">{t('generate.counter', { count: prompt.length, max: PROMPT_MAX })}</span>
        </FormField>
        <div className="flex items-center gap-3">
          <Button type="submit">{t('generate.submit')}</Button>
          {props.pending && <span className="text-sm text-muted-foreground">{t('generate.pending')}</span>}
        </div>
      </fieldset>
    </form>
  );
}

export interface GenerateFormProps {
  pending: boolean;
  onSubmit: (request: Schema<'PromptGenerateRequest'>) => void;
}

interface GenerateValues {
  subject_code: string;
  task_type_code: string;
  grade: string;
  language: string;
  track: string;
  level: number;
  count: number;
  prompt: string;
}
