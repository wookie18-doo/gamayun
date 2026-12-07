import { Feather } from 'lucide-react';
import type { ReactNode } from 'react';
import { useTranslation } from '@/shared/i18n';
import { Card } from '@/shared/ui';

export function AuthLayout(props: AuthLayoutProps) {
  const { t } = useTranslation();
  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-6">
      <div className="flex w-full max-w-md flex-col gap-6">
        <div className="flex items-center gap-3">
          <div className="flex size-10 items-center justify-center rounded-[10px] bg-primary text-primary-foreground">
            <Feather className="size-5" aria-hidden />
          </div>
          <span className="text-xl font-bold tracking-tight">{t('common.appName')}</span>
        </div>
        <Card className="gap-5 p-6">
          <div className="flex flex-col gap-1">
            <h1 className="text-2xl font-bold tracking-tight">{props.title}</h1>
            <p className="text-sm text-muted-foreground">{props.subtitle}</p>
          </div>
          {props.children}
        </Card>
        {props.footer && <div className="text-center text-sm text-muted-foreground">{props.footer}</div>}
      </div>
    </div>
  );
}

export interface AuthLayoutProps {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: ReactNode;
}
