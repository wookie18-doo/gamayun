import { Check } from 'lucide-react';
import { useConfirmAi } from '@/entities/review';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { reportError } from '@/shared/lib';
import { Button } from '@/shared/ui';

export function confidentIds(items: Schema<'ReviewItemRead'>[]): string[] {
  return items.filter((item) => item.ai !== null && !item.needs_attention).map((item) => item.assignment_id);
}

export function ConfirmAiButton(props: ConfirmAiButtonProps) {
  const { t } = useTranslation();
  const confirm = useConfirmAi();
  const ids = confidentIds(props.items);
  return (
    <Button
      disabled={ids.length === 0 || confirm.isPending}
      onClick={() => confirm.mutateAsync(ids).catch((error: unknown) => reportError(error, t('review.failed')))}
    >
      <Check className="size-[18px]" aria-hidden />
      {t('review.confirmAi', { count: ids.length })}
    </Button>
  );
}

export interface ConfirmAiButtonProps {
  items: Schema<'ReviewItemRead'>[];
}
