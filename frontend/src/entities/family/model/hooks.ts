import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Schema } from '@/shared/api';
import {
  deleteFamilyUser,
  deleteInvite,
  familyKey,
  familyUsersKey,
  fetchFamily,
  fetchFamilyUsers,
  fetchInvites,
  invitesKey,
  patchFamily,
  patchFamilyUser,
  postInvite,
} from '../api/family.api';

export function useFamily() {
  return useQuery({ queryKey: familyKey, queryFn: fetchFamily });
}

export function useUpdateFamily() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: patchFamily,
    onSuccess: (family) => queryClient.setQueryData(familyKey, family),
  });
}

export function useFamilyUsers() {
  return useQuery({ queryKey: familyUsersKey, queryFn: fetchFamilyUsers });
}

export function useUpdateFamilyUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (vars: UpdateUserVars) => patchFamilyUser(vars.id, vars.body),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: familyUsersKey }),
  });
}

export function useDeleteFamilyUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteFamilyUser,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: familyUsersKey }),
  });
}

export function useInvites() {
  return useQuery({ queryKey: invitesKey, queryFn: fetchInvites });
}

export function useCreateInvite() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: postInvite,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: invitesKey }),
  });
}

export function useRevokeInvite() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteInvite,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: invitesKey }),
  });
}

export interface UpdateUserVars {
  id: string;
  body: Schema<'FamilyUserUpdate'>;
}
