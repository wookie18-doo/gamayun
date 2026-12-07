import { useQuery } from '@tanstack/react-query';
import { fetchProgress, progressKey } from '../api/progress.api';

export function useProgress(childId: string | undefined) {
  return useQuery({
    queryKey: progressKey(childId ?? ''),
    queryFn: () => fetchProgress(childId ?? ''),
    enabled: Boolean(childId),
  });
}
