import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAtomValue } from 'jotai';
import { sessionAtom } from '@/shared/model';
import { fetchMe, meKey, patchMe, postTelegramLink } from '../api/session.api';

export function useMe() {
  const session = useAtomValue(sessionAtom);
  return useQuery({ queryKey: meKey, queryFn: fetchMe, enabled: session === 'authenticated' });
}

export function useUpdateMe() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: patchMe,
    onSuccess: (me) => queryClient.setQueryData(meKey, me),
  });
}

export function useCreateTelegramLink() {
  return useMutation({ mutationFn: postTelegramLink });
}
