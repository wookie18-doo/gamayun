import { useEffect } from 'react';
import { toast } from 'sonner';
import { onToast } from '@/shared/lib';

export function EventBridge() {
  useEffect(
    () =>
      onToast((event) => {
        toast[event.kind](event.message);
      }),
    [],
  );
  return null;
}
