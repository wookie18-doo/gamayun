import type { ReactNode } from 'react';
import { Label } from './label';

export function FormField(props: FormFieldProps) {
  const { id, label, error, children } = props;
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id} className="text-xs font-medium text-muted-foreground">
        {label}
      </Label>
      {children}
      {error && (
        <p role="alert" className="text-xs text-bad-fg">
          {error}
        </p>
      )}
    </div>
  );
}

export interface FormFieldProps {
  id: string;
  label: string;
  error?: string;
  children: ReactNode;
}
