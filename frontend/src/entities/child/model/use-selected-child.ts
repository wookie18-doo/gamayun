import { useAtom } from 'jotai';
import { selectedChildIdAtom } from '@/shared/model';
import { useChildren } from './use-children';

export function useSelectedChild() {
  const [childId, setChildId] = useAtom(selectedChildIdAtom);
  const { data, isLoading, isError } = useChildren();
  const children = data ?? [];
  const child = children.find((item) => item.id === childId) ?? children[0] ?? null;
  return { child, children, isLoading, isError, setChildId };
}
