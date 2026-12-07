import { Plus, X } from 'lucide-react';
import { useState } from 'react';
import { useChildProfile, useUpdateChild } from '@/entities/child';
import type { Schema } from '@/shared/api';
import { errorMessage } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { publishToast } from '@/shared/lib';
import { Button, Card, FormField, Input, NativeSelect } from '@/shared/ui';

const GRADES = ['g1', 'g2', 'g3', 'g4', 'g5', 'g6', 'g7'];

export function ScheduleCard(props: ScheduleCardProps) {
  const { t } = useTranslation();
  const profile = useChildProfile(props.childId).data;
  const update = useUpdateChild();
  const [fields, setFields] = useState<ScheduleFields>({});
  const [reminders, setReminders] = useState<Schema<'ReminderSchema'>[] | null>(null);
  const [newDay, setNewDay] = useState('0');
  const [newTime, setNewTime] = useState('');
  const [error, setError] = useState<string | null>(null);

  const days = t('plan.weekdays', { returnObjects: true }) as string[];
  const short = t('plan.weekdaysShort', { returnObjects: true }) as string[];
  const currentReminders = reminders ?? profile?.reminders ?? [];
  const label = (item: Schema<'ReminderSchema'>) => `${short[item.weekday]} · ${item.time.slice(0, 5)}`;
  const base = profileFields(profile);
  const value = (key: keyof ScheduleFields) => fields[key] ?? base[key];
  const pick = <K extends keyof ScheduleFields>(key: K, value: ScheduleFields[K]) => setFields((prev) => ({ ...prev, [key]: value }));

  const addReminder = () => {
    if (!newTime) {
      return;
    }
    setReminders([...currentReminders, { weekday: Number(newDay), time: newTime }]);
    setNewTime('');
  };

  const save = async () => {
    const body: Schema<'ChildProfileUpdate'> = {};
    const changed = (key: keyof ScheduleFields) => fields[key] !== undefined && fields[key] !== base[key];
    if (changed('grade')) body.grade = fields.grade as Schema<'Grade'>;
    if (changed('language')) body.language = fields.language as Schema<'Language'>;
    if (changed('draftDay')) body.draft_weekday = Number(fields.draftDay);
    if (changed('draftTime')) body.draft_time = fields.draftTime;
    if (changed('sendDay')) body.send_weekday = Number(fields.sendDay);
    if (changed('sendTime')) body.send_time = fields.sendTime;
    if (reminders) body.reminders = reminders;
    setError(null);
    try {
      await update.mutateAsync({ id: props.childId, body });
      setFields({});
      setReminders(null);
      publishToast({ kind: 'success', message: t('plan.scheduleSaved') });
    } catch (cause) {
      setError(errorMessage(cause, t('plan.saveFailed')));
    }
  };

  const dayOptions = [
    <option key="unset" value="" hidden={Boolean(profile)}>
      —
    </option>,
    ...days.map((name, index) => (
      <option key={name} value={index}>
        {name}
      </option>
    )),
  ];

  return (
    <Card role="region" aria-label={t('plan.schedule')} className="gap-4 p-5">
      <h2 className="text-base font-semibold">{t('plan.schedule')}</h2>
      <p className="text-xs text-muted-foreground">{t('plan.scheduleHint')}</p>
      <div className="grid grid-cols-2 gap-3">
        <FormField id="child-grade" label={t('plan.childGrade')}>
          <NativeSelect id="child-grade" value={value('grade')} onChange={(e) => pick('grade', e.target.value)}>
            <option value="" hidden={Boolean(profile)}>
              —
            </option>
            {GRADES.map((grade) => (
              <option key={grade} value={grade}>
                {t('week.grade', { n: grade.slice(1) })}
              </option>
            ))}
          </NativeSelect>
        </FormField>
        <FormField id="child-language" label={t('plan.childLanguage')}>
          <NativeSelect id="child-language" value={value('language')} onChange={(e) => pick('language', e.target.value)}>
            <option value="" hidden={Boolean(profile)}>
              —
            </option>
            <option value="ru">ru</option>
            <option value="sl">sl</option>
            <option value="en">en</option>
          </NativeSelect>
        </FormField>
      </div>
      <ScheduleRow title={t('plan.draftAt')}>
        <NativeSelect aria-label={`${t('plan.draftAt')}: ${t('plan.weekday')}`} value={value('draftDay')} onChange={(e) => pick('draftDay', e.target.value)}>
          {dayOptions}
        </NativeSelect>
        <Input type="time" aria-label={`${t('plan.draftAt')}: ${t('plan.time')}`} value={value('draftTime')} onChange={(e) => pick('draftTime', e.target.value)} className="w-32" />
      </ScheduleRow>
      <ScheduleRow title={t('plan.sendAt')}>
        <NativeSelect aria-label={`${t('plan.sendAt')}: ${t('plan.weekday')}`} value={value('sendDay')} onChange={(e) => pick('sendDay', e.target.value)}>
          {dayOptions}
        </NativeSelect>
        <Input type="time" aria-label={`${t('plan.sendAt')}: ${t('plan.time')}`} value={value('sendTime')} onChange={(e) => pick('sendTime', e.target.value)} className="w-32" />
      </ScheduleRow>
      <div className="flex flex-col gap-2">
        <span className="text-xs font-medium text-muted-foreground">{t('plan.reminders')}</span>
        <div className="flex flex-wrap items-center gap-2">
          {currentReminders.map((item) => (
            <span key={`${item.weekday}-${item.time}`} className="inline-flex h-7 items-center gap-1 rounded-full bg-subtle pl-3 pr-1 text-xs font-medium">
              {label(item)}
              <button
                type="button"
                aria-label={t('plan.removeReminder', { label: label(item) })}
                className="rounded-full p-1 hover:bg-border"
                onClick={() => setReminders(currentReminders.filter((other) => other !== item))}
              >
                <X className="size-3" />
              </button>
            </span>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <NativeSelect aria-label={`${t('plan.weekday')} напоминания`} value={newDay} onChange={(e) => setNewDay(e.target.value)}>
            {days.map((name, index) => (
              <option key={name} value={index}>
                {name}
              </option>
            ))}
          </NativeSelect>
          <Input type="time" aria-label={`${t('plan.time')} напоминания`} value={newTime} onChange={(e) => setNewTime(e.target.value)} className="w-32" />
          <Button type="button" variant="outline" onClick={addReminder}>
            <Plus className="size-4" />
            {t('plan.addReminder')}
          </Button>
        </div>
      </div>
      {error && (
        <p role="alert" className="text-sm text-bad-fg">
          {error}
        </p>
      )}
      <Button onClick={save} disabled={update.isPending}>
        {t('plan.saveSchedule')}
      </Button>
    </Card>
  );
}

function ScheduleRow(props: ScheduleRowProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <span className="text-xs font-medium text-muted-foreground">{props.title}</span>
      <span className="flex gap-2">{props.children}</span>
    </div>
  );
}

export interface ScheduleCardProps {
  childId: string;
}

interface ScheduleFields {
  grade?: string;
  language?: string;
  draftDay?: string;
  draftTime?: string;
  sendDay?: string;
  sendTime?: string;
}

interface ScheduleRowProps {
  title: string;
  children: React.ReactNode;
}

function profileFields(profile: Schema<'ChildProfileRead'> | undefined): Required<ScheduleFields> {
  return {
    grade: profile?.grade ?? '',
    language: profile?.language ?? '',
    draftDay: profile ? String(profile.draft_weekday) : '',
    draftTime: profile?.draft_time.slice(0, 5) ?? '',
    sendDay: profile ? String(profile.send_weekday) : '',
    sendTime: profile?.send_time.slice(0, 5) ?? '',
  };
}
