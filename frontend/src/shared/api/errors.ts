import { i18n } from '@/shared/i18n';

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

export function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    if (typeof error.detail === 'string') {
      return localizeApiError(error.detail);
    }
    if (Array.isArray(error.detail) && error.detail.length > 0) {
      const first: unknown = error.detail[0];
      if (typeof first === 'object' && first !== null && 'msg' in first && typeof first.msg === 'string') {
        return first.msg;
      }
    }
  }
  return fallback;
}

export function isNoPlanError(error: unknown): boolean {
  return error instanceof ApiError && error.detail === NO_PLAN_DETAIL;
}

const NO_PLAN_DETAIL = 'the plan of the child has no subjects';

// Interim: the backend has no error codes yet; switch this table to codes then
const KNOWN_DETAILS: Record<string, string> = {
  [NO_PLAN_DETAIL]: 'errors.noPlan',
  'subject shares must add up to 100': 'errors.sharesSum',
};

export function localizeApiError(detail: string): string {
  const key = KNOWN_DETAILS[detail];
  return key ? i18n.t(key) : detail;
}
