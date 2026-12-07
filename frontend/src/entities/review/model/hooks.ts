import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Schema } from '@/shared/api';
import { fetchQueue, fetchSubmission, postConfirmAi, postResult, reviewKeys } from '../api/review.api';
import { sortReviewItems } from '../lib/sort';

export function useReviewQueue(childId?: string) {
  return useQuery({
    queryKey: reviewKeys.queue(childId),
    queryFn: () => fetchQueue(childId),
    select: sortReviewItems,
  });
}

export function useSubmission(id: string | null) {
  return useQuery({ queryKey: reviewKeys.submission(id ?? ''), queryFn: () => fetchSubmission(id ?? ''), enabled: id !== null });
}

export function useConfirmAi() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: postConfirmAi,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: reviewKeys.all }),
  });
}

export function useSetResult() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (vars: SetResultVars) => postResult(vars.assignmentId, vars.body),
    onSuccess: () => queryClient.invalidateQueries(),
  });
}

export interface SetResultVars {
  assignmentId: string;
  body: Schema<'ResultInput'>;
}
