import { i18n } from '@/shared/i18n';

export function gradeLabel(grade: string): string {
  if (grade === 'preschool') {
    return i18n.t('week.preschool');
  }
  return i18n.t('week.grade', { n: grade.replace('g', '') });
}

export function trackLabel(track: string): string {
  return i18n.t(track === 'olympiad' ? 'week.olympiad' : 'week.regular');
}

export function childCaption(profile: CaptionProfile | null | undefined): string {
  return profile ? `${gradeLabel(profile.grade)} · ${profile.language}` : '';
}

interface CaptionProfile {
  grade: string;
  language: string;
}
