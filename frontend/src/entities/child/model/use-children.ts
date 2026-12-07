import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Schema } from '@/shared/api';
import { childProfileKey, childUsersKey, fetchChildProfile, fetchChildUsers, patchChild, postChild } from '../api/child.api';

export function useChildren() {
  return useQuery({
    queryKey: childUsersKey,
    queryFn: fetchChildUsers,
    select: (users) => users.filter((user) => user.role === 'child'),
  });
}

export function useCreateChild() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: postChild,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: childUsersKey }),
  });
}

export function useUpdateChild() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (vars: UpdateChildVars) => patchChild(vars.id, vars.body),
    onSuccess: (profile, vars) => queryClient.setQueryData(childProfileKey(vars.id), profile),
  });
}

export function useChildProfile(id: string | undefined) {
  return useQuery({
    queryKey: childProfileKey(id ?? ''),
    queryFn: () => fetchChildProfile(id as string),
    enabled: Boolean(id),
  });
}

export interface UpdateChildVars {
  id: string;
  body: Schema<'ChildProfileUpdate'>;
}
