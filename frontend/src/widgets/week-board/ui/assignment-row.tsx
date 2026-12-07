import { Lock, LockOpen, Pencil, RefreshCw, Trash2 } from 'lucide-react';
import { ExerciseCard } from '@/entities/exercise';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { gradeLabel, trackLabel } from '@/shared/lib';
import { Button } from '@/shared/ui';

export function AssignmentRow(props: AssignmentRowProps) {
  const { t } = useTranslation();
  const { assignment, editable } = props;
  const { exercise } = assignment;
  return (
    <li className="flex items-start gap-4 border-t border-subtle px-5 py-4 first:border-t-0">
      <span className="w-6 shrink-0 pt-0.5 font-mono text-sm text-muted-foreground">{assignment.position}</span>
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <ExerciseCard exercise={exercise} />
        <div className="flex flex-wrap gap-1.5">
          <Chip>{props.taskTypeName}</Chip>
          <Chip>{t('week.level', { level: exercise.level })}</Chip>
          <Chip>{gradeLabel(exercise.grade)}</Chip>
          <Chip>{trackLabel(exercise.track)}</Chip>
          <Chip>{exercise.language}</Chip>
          {assignment.carried && <Chip tone="carried">{t('week.carried')}</Chip>}
          {assignment.translated && <Chip>{t('week.translated')}</Chip>}
          {assignment.locked && <Chip>{t('week.locked')}</Chip>}
        </div>
      </div>
      {editable && (
        <div className="flex shrink-0 gap-0.5">
          <IconAction
            label={assignment.locked ? t('week.unlock') : t('week.lock')}
            onClick={props.onToggleLock}
            icon={assignment.locked ? <LockOpen className="size-[18px]" /> : <Lock className="size-[18px]" />}
          />
          <IconAction label={t('week.replace')} onClick={props.onReplace} icon={<RefreshCw className="size-[18px]" />} />
          <IconAction label={t('week.edit')} onClick={props.onEdit} icon={<Pencil className="size-[18px]" />} />
          <IconAction label={t('week.remove')} onClick={props.onRemove} icon={<Trash2 className="size-[18px]" />} />
        </div>
      )}
    </li>
  );
}

function IconAction(props: IconActionProps) {
  return (
    <Button variant="ghost" size="icon" aria-label={props.label} title={props.label} className="text-ink-3" onClick={props.onClick}>
      {props.icon}
    </Button>
  );
}

function Chip(props: ChipProps) {
  const tone = props.tone === 'carried' ? 'bg-accent-soft text-accent-fg' : 'bg-subtle text-ink-2';
  return <span className={`inline-flex h-6 items-center rounded-full px-2.5 text-xs font-medium ${tone}`}>{props.children}</span>;
}

export interface AssignmentRowProps {
  assignment: Schema<'AssignmentRead'>;
  taskTypeName: string;
  editable: boolean;
  onReplace: () => void;
  onEdit: () => void;
  onRemove: () => void;
  onToggleLock: () => void;
}

interface IconActionProps {
  label: string;
  icon: React.ReactNode;
  onClick: () => void;
}

interface ChipProps {
  tone?: 'carried';
  children: React.ReactNode;
}
