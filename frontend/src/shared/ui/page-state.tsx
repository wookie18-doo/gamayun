import { AlertTriangle } from 'lucide-react';
import { useTranslation } from '@/shared/i18n';
import { Button } from './button';
import { Skeleton } from './skeleton';

export function ErrorState(props: ErrorStateProps) {
  const { t } = useTranslation();
  return (
    <div role="alert" className="flex flex-col items-center gap-3 rounded-[14px] border border-dashed p-8 text-center">
      <AlertTriangle className="size-6 text-bad-fg" aria-hidden />
      <p className="text-sm text-muted-foreground">{props.message ?? t('errors.loadFailed')}</p>
      {props.onRetry && (
        <Button variant="outline" onClick={props.onRetry}>
          {t('common.retry')}
        </Button>
      )}
    </div>
  );
}

export function LoadingBlock(props: LoadingBlockProps) {
  return (
    <div className="flex flex-col gap-3" aria-busy="true">
      {Array.from({ length: props.rows ?? 3 }, (_, index) => (
        <Skeleton key={index} className="h-20 w-full rounded-[14px]" />
      ))}
    </div>
  );
}

export function EmptyState(props: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-[14px] border border-dashed p-10 text-center">
      <p className="font-medium">{props.title}</p>
      {props.hint && <p className="max-w-md text-sm text-muted-foreground">{props.hint}</p>}
      {props.action}
    </div>
  );
}

export interface ErrorStateProps {
  message?: string;
  onRetry?: () => void;
}

export interface LoadingBlockProps {
  rows?: number;
}

export interface EmptyStateProps {
  title: string;
  hint?: string;
  action?: React.ReactNode;
}
