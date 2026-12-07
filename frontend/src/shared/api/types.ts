import type { components } from './generated/schema';

export type Schema<K extends keyof components['schemas']> = components['schemas'][K];
