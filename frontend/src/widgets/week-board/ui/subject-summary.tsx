import { useTranslation } from '@/shared/i18n';
import { Card } from '@/shared/ui';
import { subjectMeta } from '@/entities/subject';
import type { SubjectGroup } from '../lib/summary';

export function SubjectSummary(props: SubjectSummaryProps) {
  const { t } = useTranslation();
  return (
    <section aria-label={t('week.summary')} className="grid grid-cols-[repeat(auto-fit,minmax(170px,1fr))] gap-3">
      {props.groups.map((group) => {
        const meta = subjectMeta(group.code);
        const languages = Object.entries(group.languages).map(([lang, count]) => `${lang} ${count}`).join(' · ');
        return (
          <Card key={group.code} className="gap-2 p-4">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <span className={`size-2.5 rounded-[3px] ${meta.dotClass}`} />
              {meta.label}
            </div>
            <div className="text-[26px] font-bold">{group.items.length}</div>
            <div className="text-[13px] text-muted-foreground">
              {[group.carried > 0 ? t('week.summaryCarried', { count: group.carried }) : null, languages].filter(Boolean).join(' · ')}
            </div>
          </Card>
        );
      })}
    </section>
  );
}

export interface SubjectSummaryProps {
  groups: SubjectGroup[];
}
