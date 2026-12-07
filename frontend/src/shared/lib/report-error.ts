import { errorMessage } from '@/shared/api';
import { publishToast } from './event-bus';

export function reportError(error: unknown, fallback: string): void {
  publishToast({ kind: 'error', message: errorMessage(error, fallback) });
}
