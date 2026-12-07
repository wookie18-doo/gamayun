import { ChevronLeft, ChevronRight, Plus, RefreshCw } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useMemo, useState } from 'react';
import { usePlan } from '@/entities/plan';
import { subjectMeta, useSubjects } from '@/entities/subject';
import {
  useBuildDraft, useRegenerateWeek, useUnscheduleWeek, useUpdateAssignment, useWeek, useWeeks,
} from '@/entities/week';
import { can, useMe } from '@/entities/session';
import { AddFromBaseDialog, ApproveDialog, EditDialog, RemoveDialog, ReplaceDialog } from '@/features/week-actions';
import type { Schema } from '@/shared/api';
import { isNoPlanError } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { formatDateTime, formatWeekRange, reportError } from '@/shared/lib';
import { Alert, AlertDescription, AlertTitle, Button, Card, ConfirmDialog, EmptyState, ErrorState, LoadingBlock } from '@/shared/ui';
import { groupBySubject } from '../lib/summary';
import { AssignmentRow } from './assignment-row';
import { SubjectSummary } from './subject-summary';

interface ActiveDialog {
  kind: 'replace' | 'edit' | 'remove' | 'approve' | 'add' | 'regenerate';
  assignment?: Schema<'AssignmentRead'>;
}

type Active = ActiveDialog | null;

export function WeekBoard(props: WeekBoardProps) {
  const { t } = useTranslation();
  const { childId, startsOn } = props;
  const me = useMe();
  const subjects = useSubjects();
  const weeks = useWeeks(childId, startsOn);
  const summary = weeks.data?.find((item) => item.starts_on === startsOn);
  const week = useWeek(summary?.id);
  const build = useBuildDraft(childId);
  const [active, setActive] = useState<Active>(null);
  const [lackedPlanAt, setLackedPlanAt] = useState<number | null>(null);
  const close = () => setActive(null);

  const names = useMemo(() => taskTypeNames(subjects.data), [subjects.data]);
  const groups = useMemo(() => groupBySubject(week.data?.assignments ?? []), [week.data]);
  const canEdit = can(me.data?.role, 'week:edit');
  const plan = usePlan(canEdit ? childId : undefined);
  // Backend decides: a refused build holds until the plan cache changes
  const refusedForPlan = lackedPlanAt !== null && lackedPlanAt === plan.dataUpdatedAt;
  const noPlan = canEdit && ((plan.isSuccess && plan.data.subjects.length === 0) || refusedForPlan);
  const buildDraft = () =>
    build.mutateAsync(startsOn).catch((error: unknown) => {
      reportError(error, t('week.failed'));
      setLackedPlanAt(isNoPlanError(error) ? plan.dataUpdatedAt : null);
    });

  const header = (
    <WeekHeader
      startsOn={startsOn}
      week={week.data}
      onShift={props.onShift}
      actions={week.data && canEdit ? <WeekActions week={week.data} onOpen={setActive} /> : null}
    />
  );

  if (weeks.isLoading || week.isLoading || (canEdit && plan.isLoading)) {
    return (
      <>
        {header}
        <LoadingBlock />
      </>
    );
  }
  if (weeks.isError || week.isError) {
    return (
      <>
        {header}
        <ErrorState onRetry={() => (weeks.isError ? weeks.refetch() : week.refetch())} />
      </>
    );
  }
  if ((!summary || !week.data) && noPlan) {
    return (
      <>
        {header}
        <EmptyState
          title={t('week.setupPlanTitle')}
          hint={t('week.setupPlanHint')}
          action={
            <Button asChild>
              <Link to="/plan">{t('week.openPlan')}</Link>
            </Button>
          }
        />
      </>
    );
  }
  if (!summary || !week.data) {
    return (
      <>
        {header}
        <EmptyState
          title={t('week.noWeekTitle')}
          hint={t('week.noWeekHint')}
          action={
            canEdit ? (
              <Button disabled={build.isPending} onClick={buildDraft}>
                {t('week.buildDraft')}
              </Button>
            ) : undefined
          }
        />
      </>
    );
  }

  const data = week.data;
  const editable = canEdit && (data.status === 'draft' || data.status === 'scheduled');
  return (
    <>
      {header}
      {data.shortfalls.length > 0 && (
        <Alert>
          <AlertTitle>{t('week.shortfalls')}</AlertTitle>
          <AlertDescription>
            <ul>
              {data.shortfalls.map((item) => (
                <li key={`${item.subject_code}-${item.task_type_code}`}>
                  {t('week.shortfallItem', {
                    subject: subjectMeta(item.subject_code).label,
                    type: names.get(item.task_type_code) ?? item.task_type_code,
                    count: item.missing,
                  })}
                </li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      )}
      {groups.length === 0 ? (
        <EmptyState title={t('week.emptyWeek')} hint={t('week.emptyWeekHint')} />
      ) : (
        <>
          <SubjectSummary groups={groups} />
          {groups.map((group) => (
            <GroupCard key={group.code} group={group} names={names} editable={editable} onOpen={setActive} />
          ))}
        </>
      )}
      {active?.kind === 'replace' && active.assignment && (
        <ReplaceDialog assignmentId={active.assignment.id} subjectCode={active.assignment.subject_code} onClose={close} />
      )}
      {active?.kind === 'edit' && active.assignment && <EditDialog assignment={active.assignment} onClose={close} />}
      {active?.kind === 'remove' && active.assignment && (
        <RemoveDialog assignmentId={active.assignment.id} onClose={close} />
      )}
      {active?.kind === 'approve' && <ApproveDialog weekId={data.id} onClose={close} />}
      {active?.kind === 'add' && <AddFromBaseDialog weekId={data.id} onClose={close} />}
      {active?.kind === 'regenerate' && <RegenerateConfirm weekId={data.id} onClose={close} />}
    </>
  );
}

function WeekHeader(props: WeekHeaderProps) {
  const { t } = useTranslation();
  const { week } = props;
  const status = week?.status;
  const when = week?.send_at ?? week?.sent_at;
  const tone = status === 'draft' ? 'bg-warn-soft text-warn-fg' : status === 'closed' ? 'bg-subtle text-ink-2' : 'bg-ok-soft text-ok-fg';
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="flex flex-col gap-2.5">
        <div className="flex items-center gap-1">
          <Button variant="ghost" size="icon" aria-label={t('week.prev')} onClick={() => props.onShift(-1)}>
            <ChevronLeft className="size-5" />
          </Button>
          <h1 className="text-[28px] font-bold tracking-tight">{t('week.title', { range: formatWeekRange(props.startsOn) })}</h1>
          <Button variant="ghost" size="icon" aria-label={t('week.next')} onClick={() => props.onShift(1)}>
            <ChevronRight className="size-5" />
          </Button>
        </div>
        {status && (
          <div className="flex flex-wrap items-center gap-2 pl-3">
            <span className={`inline-flex h-6 items-center rounded-full px-2.5 text-xs font-medium ${tone}`}>
              {t(`week.status.${status}`)}
            </span>
            <span className="text-sm text-muted-foreground">
              {t(`week.statusHint.${status}`, { when: when ? formatDateTime(when) : '' })}
            </span>
          </div>
        )}
      </div>
      {props.actions}
    </header>
  );
}

function WeekActions(props: WeekActionsProps) {
  const { t } = useTranslation();
  const unschedule = useUnscheduleWeek();
  const { week } = props;
  return (
    <div className="flex flex-wrap gap-2.5">
      {week.status === 'draft' && (
        <>
          <Button variant="outline" onClick={() => props.onOpen({ kind: 'regenerate' })}>
            <RefreshCw className="size-[18px]" />
            {t('week.regenerateAll')}
          </Button>
          <Button variant="outline" onClick={() => props.onOpen({ kind: 'add' })}>
            <Plus className="size-[18px]" />
            {t('week.addFromBase')}
          </Button>
          <Button onClick={() => props.onOpen({ kind: 'approve' })}>{t('week.approve')}</Button>
        </>
      )}
      {week.status === 'scheduled' && (
        <Button
          variant="outline"
          disabled={unschedule.isPending}
          onClick={() => unschedule.mutateAsync(week.id).catch((error: unknown) => reportError(error, t('week.failed')))}
        >
          {t('week.unschedule')}
        </Button>
      )}
    </div>
  );
}

function GroupCard(props: GroupCardProps) {
  const { t } = useTranslation();
  const update = useUpdateAssignment();
  const meta = subjectMeta(props.group.code);
  return (
    <Card aria-labelledby={`sec-${props.group.code}`} className="gap-0 overflow-hidden py-0">
      <div className="flex items-center gap-2.5 px-5 py-4">
        <span className={`size-2.5 rounded-[3px] ${meta.dotClass}`} />
        <h2 id={`sec-${props.group.code}`} className="text-base font-semibold">
          {meta.label}
        </h2>
        <span className="text-sm text-muted-foreground">
          {t('week.count', { count: props.group.items.length, total: props.group.items.length })}
        </span>
      </div>
      <ul>
        {props.group.items.map((assignment) => (
          <AssignmentRow
            key={assignment.id}
            assignment={assignment}
            taskTypeName={props.names.get(assignment.task_type_code) ?? assignment.task_type_code}
            editable={props.editable}
            onReplace={() => props.onOpen({ kind: 'replace', assignment })}
            onEdit={() => props.onOpen({ kind: 'edit', assignment })}
            onRemove={() => props.onOpen({ kind: 'remove', assignment })}
            onToggleLock={() =>
              update
                .mutateAsync({ id: assignment.id, body: { locked: !assignment.locked } })
                .catch((error: unknown) => reportError(error, t('week.failed')))
            }
          />
        ))}
      </ul>
    </Card>
  );
}

function RegenerateConfirm(props: RegenerateConfirmProps) {
  const { t } = useTranslation();
  const regenerate = useRegenerateWeek();
  return (
    <ConfirmDialog
      open
      title={t('week.regenerateConfirm')}
      pending={regenerate.isPending}
      onCancel={props.onClose}
      onConfirm={() =>
        regenerate
          .mutateAsync(props.weekId)
          .then(props.onClose)
          .catch((error: unknown) => {
            reportError(error, t('week.failed'));
            props.onClose();
          })
      }
    />
  );
}

function taskTypeNames(subjects: Schema<'SubjectRead'>[] | undefined): Map<string, string> {
  const map = new Map<string, string>();
  subjects?.forEach((subject) => subject.task_types.forEach((type) => map.set(type.code, type.name)));
  return map;
}

export interface WeekBoardProps {
  childId: string;
  startsOn: string;
  onShift: (weeks: number) => void;
}

interface WeekHeaderProps {
  startsOn: string;
  week: Schema<'WeekRead'> | undefined;
  onShift: (weeks: number) => void;
  actions: React.ReactNode;
}

interface WeekActionsProps {
  week: Schema<'WeekRead'>;
  onOpen: (active: Active) => void;
}

interface GroupCardProps {
  group: ReturnType<typeof groupBySubject>[number];
  names: Map<string, string>;
  editable: boolean;
  onOpen: (active: Active) => void;
}

interface RegenerateConfirmProps {
  weekId: string;
  onClose: () => void;
}
