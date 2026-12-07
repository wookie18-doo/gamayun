import type { Schema } from '@/shared/api';

export type RoleName = Schema<'Role'>;

export type Action =
  | 'family:manage'
  | 'member:manage'
  | 'invite:parent'
  | 'invite:child'
  | 'child:manage'
  | 'week:edit'
  | 'review:verdict'
  | 'content:manage'
  | 'progress:view';

const PARENT_ACTIONS: Action[] = ['invite:child', 'child:manage', 'week:edit', 'review:verdict', 'content:manage', 'progress:view'];

const MATRIX: Record<RoleName, Action[]> = {
  owner: ['family:manage', 'member:manage', 'invite:parent', ...PARENT_ACTIONS],
  parent: PARENT_ACTIONS,
  child: [],
};

export function can(role: string | undefined, action: Action): boolean {
  if (role !== 'owner' && role !== 'parent' && role !== 'child') {
    return false;
  }
  return MATRIX[role].includes(action);
}
