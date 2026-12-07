import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Schema } from '@/shared/api';
import {
  fetchWeek,
  fetchWeeks,
  patchAssignment,
  postApprove,
  postAssignment,
  postDraft,
  postRegenerateAssignment,
  postRegenerateWeek,
  postReschedule,
  postUnschedule,
  removeAssignment,
  weekKeys,
} from '../api/week.api';

export function useWeeks(childId: string | undefined, from?: string) {
  return useQuery({
    queryKey: weekKeys.list(childId ?? '', from),
    queryFn: () => fetchWeeks(childId ?? '', from),
    enabled: Boolean(childId),
  });
}

export function useWeek(id: string | undefined) {
  return useQuery({ queryKey: weekKeys.detail(id ?? ''), queryFn: () => fetchWeek(id ?? ''), enabled: Boolean(id) });
}

function useWeekMutation<V, R>(fn: (vars: V) => Promise<R>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: fn, onSuccess: () => queryClient.invalidateQueries({ queryKey: weekKeys.all }) });
}

export function useBuildDraft(childId: string) {
  return useWeekMutation((startsOn: string) => postDraft(childId, startsOn));
}

export function useRegenerateWeek() {
  return useWeekMutation(postRegenerateWeek);
}

export function useApproveWeek() {
  return useWeekMutation((vars: ApproveVars) => postApprove(vars.id, vars.send_at));
}

export function useRescheduleWeek() {
  return useWeekMutation((vars: RescheduleVars) => postReschedule(vars.id, vars.send_at));
}

export function useUnscheduleWeek() {
  return useWeekMutation(postUnschedule);
}

export function useAddAssignment() {
  return useWeekMutation((vars: AddAssignmentVars) => postAssignment(vars.weekId, vars.exerciseId));
}

export function useRegenerateAssignment() {
  return useWeekMutation((vars: RegenerateAssignmentVars) => postRegenerateAssignment(vars.id, vars.wish));
}

export function useUpdateAssignment() {
  return useWeekMutation((vars: UpdateAssignmentVars) => patchAssignment(vars.id, vars.body));
}

export function useRemoveAssignment() {
  return useWeekMutation(removeAssignment);
}

export interface ApproveVars {
  id: string;
  send_at?: string | null;
}

export interface RescheduleVars {
  id: string;
  send_at: string;
}

export interface AddAssignmentVars {
  weekId: string;
  exerciseId: string;
}

export interface RegenerateAssignmentVars {
  id: string;
  wish: Schema<'Wish'>;
}

export interface UpdateAssignmentVars {
  id: string;
  body: Schema<'AssignmentPatch'>;
}
