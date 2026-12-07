import type { Schema } from '@/shared/api';

export type InviteStatus = 'active' | 'used' | 'expired' | 'revoked';

export function inviteStatus(invite: Schema<'InviteRead'>, now: Date = new Date()): InviteStatus {
  if (invite.revoked_at) {
    return 'revoked';
  }
  if (invite.used_at) {
    return 'used';
  }
  return new Date(invite.expires_at) <= now ? 'expired' : 'active';
}

export function formatInviteCode(code: string): string {
  const clean = code.replace(/[^0-9a-z]/gi, '').toUpperCase();
  return clean.length === 8 ? `${clean.slice(0, 4)}-${clean.slice(4)}` : code;
}
