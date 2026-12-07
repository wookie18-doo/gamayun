import { useMemo, useState } from 'react';
import { exerciseText } from '@/entities/exercise';
import { subjectMeta, useSubjects } from '@/entities/subject';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { cn } from '@/shared/lib';
import { Button, LoadingBlock } from '@/shared/ui';
import { ReviewDetail } from './review-detail';

export function ReviewWorkspace(props: ReviewWorkspaceProps) {
  const { t } = useTranslation();
  const subjects = useSubjects();
  const [subject, setSubject] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const counts = useMemo(() => countBySubject(props.items), [props.items]);
  const visible = subject ? props.items.filter((item) => item.subject_code === subject) : props.items;
  const selected = visible.find((item) => item.assignment_id === selectedId) ?? visible[0] ?? null;
  const taskType = (item: Schema<'ReviewItemRead'>) => findTaskType(subjects.data, item);

  if (subjects.isLoading) {
    return <LoadingBlock />;
  }
  return (
    <div className="flex flex-col gap-4">
      <div role="group" aria-label={t('review.filter')} className="flex flex-wrap gap-2">
        <FilterChip active={subject === null} onClick={() => setSubject(null)}>
          {t('common.all')} · {props.items.length}
        </FilterChip>
        {[...counts.entries()].map(([code, count]) => (
          <FilterChip key={code} active={subject === code} onClick={() => setSubject(code)}>
            {subjectMeta(code).label} · {count}
          </FilterChip>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(260px,360px)_1fr]">
        <section aria-label={t('review.queue')} className="flex flex-col gap-2">
          <p className="text-xs font-medium text-muted-foreground">{t('review.queueHint')}</p>
          {visible.map((item) => (
            <button
              key={item.assignment_id}
              type="button"
              onClick={() => setSelectedId(item.assignment_id)}
              className={cn(
                'flex flex-col gap-1.5 rounded-[14px] border bg-card p-3 text-left transition-colors hover:bg-subtle',
                selected?.assignment_id === item.assignment_id && 'border-accent-line bg-accent-soft',
              )}
            >
              <span className="flex items-center gap-2 text-sm font-semibold">
                <span className={`size-2.5 rounded-[3px] ${subjectMeta(item.subject_code).dotClass}`} />
                {subjectMeta(item.subject_code).label} · {taskType(item)?.name ?? item.task_type_code}
              </span>
              <span className="line-clamp-2 text-sm text-ink-2">{exerciseText(item.exercise.body)}</span>
              <span className="flex flex-wrap gap-1.5 text-xs">
                {item.needs_attention && <Tag tone="warn">{t('review.confidence', { value: confidencePercent(item) })}</Tag>}
                {item.ai && <Tag>{t(`review.aiResult.${item.ai.result}`)}</Tag>}
                {!item.ai && <Tag>{t('review.aiResult.needs_parent')}</Tag>}
              </span>
            </button>
          ))}
        </section>
        {selected && (
          <ReviewDetail
            key={selected.assignment_id}
            item={selected}
            taskTypeName={taskType(selected)?.name ?? selected.task_type_code}
            parentChecked={taskType(selected)?.check_mode !== undefined && taskType(selected)?.check_mode !== 'auto'}
          />
        )}
      </div>
    </div>
  );
}

function FilterChip(props: FilterChipProps) {
  return (
    <Button
      type="button"
      size="sm"
      variant={props.active ? 'default' : 'outline'}
      aria-pressed={props.active}
      className={cn(props.active && 'bg-ink text-on-ink hover:bg-ink/90')}
      onClick={props.onClick}
    >
      {props.children}
    </Button>
  );
}

function Tag(props: TagProps) {
  const tone = props.tone === 'warn' ? 'bg-warn-soft text-warn-fg' : 'bg-subtle text-ink-2';
  return <span className={`inline-flex h-6 items-center rounded-full px-2.5 font-medium ${tone}`}>{props.children}</span>;
}

function confidencePercent(item: Schema<'ReviewItemRead'>): number {
  return Math.round((item.ai?.confidence ?? 0) * 100);
}

function countBySubject(items: Schema<'ReviewItemRead'>[]): Map<string, number> {
  const counts = new Map<string, number>();
  items.forEach((item) => counts.set(item.subject_code, (counts.get(item.subject_code) ?? 0) + 1));
  return counts;
}

function findTaskType(subjects: Schema<'SubjectRead'>[] | undefined, item: Schema<'ReviewItemRead'>) {
  return subjects?.find((subject) => subject.code === item.subject_code)?.task_types.find((type) => type.code === item.task_type_code);
}

export interface ReviewWorkspaceProps {
  items: Schema<'ReviewItemRead'>[];
}

interface FilterChipProps {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}

interface TagProps {
  tone?: 'warn';
  children: React.ReactNode;
}
