import { useState } from 'react';
import { useSubjects } from '@/entities/subject';
import { useRegenerateAssignment } from '@/entities/week';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { cn, reportError } from '@/shared/lib';
import {
  Button, Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, Input, Label, NativeSelect, Select, SelectContent,
  SelectItem, SelectTrigger, SelectValue,
} from '@/shared/ui';

const ANY = 'any';
const GRADES = ['g1', 'g2', 'g3', 'g4', 'g5'];

export function ReplaceDialog(props: ReplaceDialogProps) {
  const { t } = useTranslation();
  const regenerate = useRegenerateAssignment();
  const subject = useSubjects().data?.find((item) => item.code === props.subjectCode);
  const [taskType, setTaskType] = useState(ANY);
  const [topic, setTopic] = useState(ANY);
  const [delta, setDelta] = useState(0);
  const [note, setNote] = useState('');
  const [grade, setGrade] = useState(ANY);
  const [track, setTrack] = useState(ANY);
  const [language, setLanguage] = useState(ANY);

  const submit = async () => {
    const wish: Schema<'Wish'> = { level_delta: delta };
    if (note.trim()) {
      wish.note = note.trim();
    }
    if (taskType !== ANY) {
      wish.task_type_code = taskType;
    }
    if (topic !== ANY) {
      wish.topic_code = topic;
    }
    if (grade !== ANY) {
      wish.grade = grade as Schema<'Grade'>;
    }
    if (track !== ANY) {
      wish.track = track as Schema<'Track'>;
    }
    if (language !== ANY) {
      wish.language = language as Schema<'Language'>;
    }
    try {
      await regenerate.mutateAsync({ id: props.assignmentId, wish });
      props.onClose();
    } catch (error) {
      reportError(error, t('week.failed'));
    }
  };

  const levels = [
    { value: -1, label: t('week.easier') },
    { value: 0, label: t('week.same') },
    { value: 1, label: t('week.harder') },
  ];

  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('week.wishTitle')}</DialogTitle>
        </DialogHeader>
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <span className="text-xs font-medium text-muted-foreground">{t('week.difficulty')}</span>
            <div className="flex gap-2">
              {levels.map((level) => (
                <Button
                  key={level.value}
                  type="button"
                  size="sm"
                  variant={delta === level.value ? 'default' : 'outline'}
                  aria-pressed={delta === level.value}
                  className={cn(delta === level.value && 'bg-ink text-on-ink hover:bg-ink/90')}
                  onClick={() => setDelta(level.value)}
                >
                  {level.label}
                </Button>
              ))}
            </div>
          </div>
          {subject && (
            <div className="grid grid-cols-2 gap-3">
              <CodeField label={t('week.taskType')} value={taskType} onChange={setTaskType} options={subject.task_types} />
              <CodeField label={t('week.topic')} value={topic} onChange={setTopic} options={subject.topics} />
            </div>
          )}
          <div className="grid grid-cols-3 gap-3">
            <PickField label={t('week.gradeTrack')} value={grade} onChange={setGrade}>
              {GRADES.map((item) => (
                <SelectItem key={item} value={item}>
                  {t('week.grade', { n: item.slice(1) })}
                </SelectItem>
              ))}
            </PickField>
            <PickField label={t('week.track')} value={track} onChange={setTrack}>
              <SelectItem value="regular">{t('week.regular')}</SelectItem>
              <SelectItem value="olympiad">{t('week.olympiad')}</SelectItem>
            </PickField>
            <PickField label={t('week.language')} value={language} onChange={setLanguage}>
              <SelectItem value="ru">ru</SelectItem>
              <SelectItem value="sl">sl</SelectItem>
              <SelectItem value="en">en</SelectItem>
            </PickField>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="wish-note" className="text-xs font-medium text-muted-foreground">
              {t('week.note')}
            </Label>
            <Input id="wish-note" value={note} onChange={(event) => setNote(event.target.value)} />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={props.onClose}>
            {t('common.cancel')}
          </Button>
          <Button onClick={submit} disabled={regenerate.isPending}>
            {t('week.pick')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function PickField(props: PickFieldProps) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-muted-foreground">{props.label}</span>
      <Select value={props.value} onValueChange={props.onChange}>
        <SelectTrigger aria-label={props.label} className="w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={ANY}>{t('common.all')}</SelectItem>
          {props.children}
        </SelectContent>
      </Select>
    </div>
  );
}

function CodeField(props: CodeFieldProps) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={`wish-${props.label}`} className="text-xs font-medium text-muted-foreground">
        {props.label}
      </Label>
      <NativeSelect id={`wish-${props.label}`} className="w-full" value={props.value} onChange={(e) => props.onChange(e.target.value)}>
        <option value={ANY}>{t('common.all')}</option>
        {props.options.map((item) => (
          <option key={item.code} value={item.code}>
            {item.name}
          </option>
        ))}
      </NativeSelect>
    </div>
  );
}

export interface ReplaceDialogProps {
  assignmentId: string;
  subjectCode: string;
  onClose: () => void;
}

interface PickFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  children: React.ReactNode;
}

interface CodeFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: CodeOption[];
}

interface CodeOption {
  code: string;
  name: string;
}
