import { useSelectedChild } from '@/entities/child';
import { ErrorState, LoadingBlock } from '@/shared/ui';
import { NoChild } from '@/widgets/empty-state';
import { PlanEditor } from '@/widgets/plan-editor';

export function PlanPage() {
  const { child, isLoading, isError } = useSelectedChild();
  if (isLoading) {
    return <LoadingBlock />;
  }
  if (isError) {
    return <ErrorState />;
  }
  if (!child) {
    return <NoChild />;
  }
  return <PlanEditor childId={child.id} />;
}
