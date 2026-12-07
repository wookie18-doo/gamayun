import { atom, createStore } from 'jotai';
import { atomWithStorage } from 'jotai/utils';
import { readTheme } from '@/shared/config';
import type { Theme } from '@/shared/config';

export type SessionState = 'anonymous' | 'authenticated';

export const sessionAtom = atom<SessionState>('anonymous');
export const themeAtom = atom<Theme>(readTheme());
export const selectedChildIdAtom = atomWithStorage<string | null>('gamayun.child', null);

export const appStore = createStore();
