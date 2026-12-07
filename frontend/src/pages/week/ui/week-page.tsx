import { useSearchParams } from 'react-router-dom';
import { useSelectedChild } from '@/entities/child';
import { addDays, mondayOf, parseIsoDate, toIsoDate } from '@/entities/week';
import { ErrorState, LoadingBlock } from '@/shared/ui';
import { NoChild } from '@/widgets/empty-state';
import { WeekBoard } from '@/widgets/week-board';

export function WeekPage() {
  const { child, isLoading, isError } = useSelectedChild();
  const [params, setParams] = useSearchParams();
  const startsOn = params.get('week') ?? toIsoDate(mondayOf(new Date()));

  const shift = (weeks: number) => {
    const next = toIsoDate(addDays(parseIsoDate(startsOn), weeks * 7));
    setParams({ week: next }, { replace: true });
  };

  if (isLoading) {
    return <LoadingBlock />;
  }
  if (isError) {
    return <ErrorState />;
  }
  if (!child) {
    return <NoChild />;
  }
  return <WeekBoard childId={child.id} startsOn={startsOn} onShift={shift} />;
}
