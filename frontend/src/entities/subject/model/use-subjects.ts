import { useQuery } from '@tanstack/react-query';
import { fetchSubjects, subjectsKey } from '../api/subject.api';

export function useSubjects() {
  return useQuery({ queryKey: subjectsKey, queryFn: fetchSubjects, staleTime: 5 * 60_000 });
}
