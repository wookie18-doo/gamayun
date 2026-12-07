import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Schema } from '@/shared/api';
import { fetchPlan, planKey, putPlan } from '../api/plan.api';

export function usePlan(childId: string | undefined) {
  return useQuery({ queryKey: planKey(childId ?? ''), queryFn: () => fetchPlan(childId ?? ''), enabled: Boolean(childId) });
}

export function useSetPlan(childId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: Schema<'PlanUpdate'>) => putPlan(childId, body),
    onSuccess: (plan) => queryClient.setQueryData(planKey(childId), plan),
  });
}
