import { useMemo, useState } from 'react';
import { useBooks } from '@/entities/book';
import { usePlan, useSetPlan } from '@/entities/plan';
import { subjectMeta, useSubjects } from '@/entities/subject';
import { ScheduleCard } from '@/features/child-settings';
import type { Schema } from '@/shared/api';
import { errorMessage } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { publishToast } from '@/shared/lib';
import { Alert, AlertDescription, Button, Card, Checkbox, ErrorState, FormField, Input, LoadingBlock, NativeSelect } from '@/shared/ui';
import { availableSubjects, defaultShare, distribute, equalSplit, validatePlan } from '../lib/plan-math';

type Subject = Schema<'SubjectShareDTO'>;

const GRADES = ['g1', 'g2', 'g3', 'g4', 'g5', 'g6', 'g7'];
const LANGUAGES = ['ru', 'sl'];

export function PlanEditor(props: PlanEditorProps) {
  const plan = usePlan(props.childId);
  const subjects = useSubjects();
  const books = useBooks({ scope: 'all' });

  if (plan.isLoading) {
    return <LoadingBlock />;
  }
  if (plan.isError || !plan.data) {
    return <ErrorState onRetry={() => plan.refetch()} />;
  }
  return (
    <div className="flex flex-col gap-4">
      <PlanForm
        key={JSON.stringify(plan.data)}
        childId={props.childId}
        plan={plan.data}
        catalog={subjects.data ?? []}
        books={books.data ?? []}
      />
      <ScheduleCard childId={props.childId} />
    </div>
  );
}

function PlanForm(props: PlanFormProps) {
  const { t } = useTranslation();
  const save = useSetPlan(props.childId);
  const [total, setTotal] = useState(String(props.plan.weekly_total));
  const [useGenerated, setUseGenerated] = useState(props.plan.use_generated);
  const [subjects, setSubjects] = useState<Subject[]>(props.plan.subjects);
  const [excluded, setExcluded] = useState<string[]>(props.plan.excluded_book_ids);
  const [error, setError] = useState<string | null>(null);

  const issues = useMemo(() => validatePlan(subjects), [subjects]);
  const totalNumber = Number(total);
  const counts = distribute(totalNumber, subjects.map((item) => item.percent));
  const body: Schema<'PlanUpdate'> = { weekly_total: totalNumber, use_generated: useGenerated, subjects, excluded_book_ids: excluded };
  const original: Schema<'PlanUpdate'> = {
    weekly_total: props.plan.weekly_total,
    use_generated: props.plan.use_generated,
    subjects: props.plan.subjects,
    excluded_book_ids: props.plan.excluded_book_ids,
  };
  const dirty = JSON.stringify(body) !== JSON.stringify(original);
  const invalid = issues.length > 0 || !Number.isInteger(totalNumber) || totalNumber < 1;
  const subjectsIssue = issues.find((issue) => issue.scope === 'subjects');

  const addable = availableSubjects(props.catalog, subjects);
  const addSubject = (code: string) => setSubjects((prev) => [...prev, defaultShare(prev, code)]);
  const removeSubject = (code: string) => setSubjects((prev) => prev.filter((item) => item.subject_code !== code));
  const splitEqually = () => {
    const parts = equalSplit(subjects.length);
    setSubjects((prev) => prev.map((item, index) => ({ ...item, percent: parts[index] })));
  };

  const patch = (code: string, change: (subject: Subject) => Subject) =>
    setSubjects((prev) => prev.map((item) => (item.subject_code === code ? change(item) : item)));

  const submit = async () => {
    setError(null);
    try {
      await save.mutateAsync(body);
      publishToast({ kind: 'success', message: t('plan.saved') });
    } catch (cause) {
      setError(errorMessage(cause, t('plan.saveFailed')));
    }
  };

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <h1 className="text-[28px] font-bold tracking-tight">{t('plan.title')}</h1>
          <p className="text-sm text-muted-foreground">{t('plan.subtitle')}</p>
        </div>
        <div className="flex gap-2.5">
          <Button
            variant="outline"
            disabled={!dirty}
            onClick={() => {
              setTotal(String(props.plan.weekly_total));
              setUseGenerated(props.plan.use_generated);
              setSubjects(props.plan.subjects);
              setExcluded(props.plan.excluded_book_ids);
              setError(null);
            }}
          >
            {t('plan.reset')}
          </Button>
          <Button onClick={submit} disabled={!dirty || invalid || save.isPending}>
            {t('plan.save')}
          </Button>
        </div>
      </header>
      {error && (
        <Alert variant="destructive" role="alert">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      <Card role="region" aria-label={t('plan.volume')} className="gap-4 p-5">
        <h2 className="text-base font-semibold">{t('plan.volume')}</h2>
        <FormField id="plan-total" label={t('plan.weeklyTotal')}>
          <Input id="plan-total" type="number" min={1} className="w-32 font-mono" value={total} onChange={(e) => setTotal(e.target.value)} />
        </FormField>
        <label className="flex items-center gap-2 text-sm">
          <Checkbox checked={useGenerated} onCheckedChange={(value) => setUseGenerated(value === true)} />
          {t('plan.useGenerated')}
        </label>
        <p className="text-xs text-muted-foreground">{t('plan.volumeHint')}</p>
      </Card>
      <Card role="region" aria-label={t('plan.shares')} className="gap-4 p-5">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-base font-semibold">{t('plan.shares')}</h2>
          <span className={`inline-flex h-6 items-center rounded-full px-2.5 text-xs font-medium ${subjectsIssue ? 'bg-bad-soft text-bad-fg' : 'bg-ok-soft text-ok-fg'}`}>
            {subjectsIssue ? t('plan.sum', { sum: subjectsIssue.sum }) : t('plan.sumOk', { total: totalNumber || 0 })}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {addable.length > 0 && (
            <NativeSelect aria-label={t('plan.addSubject')} value="" onChange={(e) => e.target.value && addSubject(e.target.value)}>
              <option value="">{t('plan.addSubject')}…</option>
              {addable.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.name}
                </option>
              ))}
            </NativeSelect>
          )}
          {subjects.length > 1 && (
            <Button type="button" variant="outline" onClick={splitEqually}>
              {t('plan.equalSplit')}
            </Button>
          )}
        </div>
        {subjects.length === 0 && <p className="text-sm text-muted-foreground">{t('plan.emptyPlan')}</p>}
        <div className="overflow-x-auto" hidden={subjects.length === 0}>
          <table className="w-full min-w-[720px] text-sm">
            <thead>
              <tr className="text-left text-xs font-medium text-muted-foreground">
                <th className="py-2">{t('plan.subject')}</th>
                <th>{t('plan.share')}</th>
                <th>{t('plan.count')}</th>
                <th>{t('plan.grade')}</th>
                <th>{t('plan.olympiad')}</th>
                <th>{t('plan.languages')}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {subjects.map((subject, index) => (
                <SubjectRows
                  key={subject.subject_code}
                  subject={subject}
                  count={counts[index]}
                  catalog={props.catalog.find((item) => item.code === subject.subject_code)}
                  issues={issues}
                  onChange={(change) => patch(subject.subject_code, change)}
                  onRemove={() => removeSubject(subject.subject_code)}
                />
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted-foreground">{t('plan.sharesHint')}</p>
      </Card>
      <Card role="region" aria-label={t('plan.books')} className="gap-3 p-5">
        <h2 className="text-base font-semibold">{t('plan.books')}</h2>
        {props.books.length === 0 && <p className="text-sm text-muted-foreground">{t('plan.noBooks')}</p>}
        {props.books.map((book) => (
          <label key={book.id} className="flex items-center gap-3 text-sm">
            <Checkbox
              checked={!excluded.includes(book.id)}
              onCheckedChange={(value) =>
                setExcluded((prev) => (value === true ? prev.filter((id) => id !== book.id) : [...prev, book.id]))
              }
            />
            <span className="flex flex-1 flex-col">
              <span className="font-medium">{book.title}</span>
              <span className="text-xs text-muted-foreground">
                {subjectMeta(book.subject_code).label} · {book.language} · {book.pages_count}
              </span>
            </span>
            <span className="rounded-full bg-subtle px-2.5 py-0.5 text-xs">{t(`plan.scope.${book.visibility}`)}</span>
          </label>
        ))}
        <p className="text-xs text-muted-foreground">{t('plan.booksHint')}</p>
      </Card>
    </>
  );
}

function SubjectRows(props: SubjectRowsProps) {
  const { t } = useTranslation();
  const { subject, catalog, issues } = props;
  const label = subjectMeta(subject.subject_code).label;
  const typesIssue = issues.find((issue) => issue.scope === `types:${subject.subject_code}`);
  const languagesIssue = issues.find((issue) => issue.scope === `languages:${subject.subject_code}`);
  const number = (value: string) => (value === '' ? 0 : Number(value));

  const setLanguage = (language: string, value: string) =>
    props.onChange((prev) => {
      const rest = (prev.languages ?? []).filter((item) => item.language !== language);
      const next = number(value) > 0 ? [...rest, { language: language as Schema<'Language'>, percent: number(value) }] : rest;
      const copy: Subject = { ...prev, languages: next };
      if (next.length === 0) delete copy.languages;
      return copy;
    });

  const toggleTypes = () =>
    props.onChange((prev) => {
      const copy = { ...prev };
      if (prev.task_types && prev.task_types.length > 0) {
        delete copy.task_types;
      } else {
        const codes = catalog?.task_types.map((type) => type.code) ?? [];
        const parts = distribute(100, codes.map(() => 1));
        copy.task_types = codes.map((code, i) => ({ task_type_code: code, percent: parts[i] }));
      }
      return copy;
    });

  return (
    <>
      <tr className="border-t align-middle">
        <td className="py-2">
          <span className="flex items-center gap-2 font-medium">
            <span className={`size-2.5 rounded-[3px] ${subjectMeta(subject.subject_code).dotClass}`} />
            {label}
          </span>
        </td>
        <td>
          <Input
            type="number"
            min={0}
            max={100}
            aria-label={`Доля: ${label}`}
            className="w-20 font-mono"
            value={subject.percent}
            onChange={(e) => props.onChange((prev) => ({ ...prev, percent: number(e.target.value) }))}
          />
        </td>
        <td className="font-mono">{props.count}</td>
        <td>
          <NativeSelect
            aria-label={`Класс: ${label}`}
            value={subject.grade ?? ''}
            onChange={(e) =>
              props.onChange((prev) => {
                const copy = { ...prev };
                if (e.target.value) copy.grade = e.target.value as Schema<'Grade'>;
                else delete copy.grade;
                return copy;
              })
            }
          >
            <option value="">—</option>
            {GRADES.map((grade) => (
              <option key={grade} value={grade}>
                {t('week.grade', { n: grade.slice(1) })}
              </option>
            ))}
          </NativeSelect>
        </td>
        <td>
          <Input
            type="number"
            min={0}
            max={100}
            aria-label={`Олимпиадные: ${label}`}
            className="w-20 font-mono"
            value={subject.olympiad_percent ?? ''}
            onChange={(e) =>
              props.onChange((prev) => {
                const copy = { ...prev };
                if (e.target.value === '') delete copy.olympiad_percent;
                else copy.olympiad_percent = number(e.target.value);
                return copy;
              })
            }
          />
        </td>
        <td>
          <span className="flex gap-1.5">
            {LANGUAGES.map((language) => (
              <Input
                key={language}
                type="number"
                min={0}
                max={100}
                placeholder={language}
                aria-label={`Язык ${language}: ${label}`}
                className="w-16 font-mono"
                value={subject.languages?.find((item) => item.language === language)?.percent ?? ''}
                onChange={(e) => setLanguage(language, e.target.value)}
              />
            ))}
          </span>
          {languagesIssue && <span className="text-xs text-bad-fg">{t('plan.languagesSum', { sum: languagesIssue.sum })}</span>}
        </td>
        <td>
          <Button type="button" variant="ghost" size="sm" className="text-bad-fg" aria-label={t('plan.removeSubjectOf', { label })} onClick={props.onRemove}>
            {t('plan.removeSubject')}
          </Button>
        </td>
      </tr>
      {catalog && catalog.task_types.length > 1 && (
        <tr>
          <td colSpan={7} className="pb-2 pl-5 text-xs text-muted-foreground">
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" className="text-accent-fg hover:underline" onClick={toggleTypes}>
                {subject.task_types && subject.task_types.length > 0 ? t('plan.typesEqual') : t('plan.setTypes')}
              </button>
              {subject.task_types?.map((type) => (
                <label key={type.task_type_code} className="flex items-center gap-1.5">
                  {catalog.task_types.find((item) => item.code === type.task_type_code)?.name ?? type.task_type_code}
                  <Input
                    type="number"
                    min={0}
                    max={100}
                    aria-label={`Доля типа ${type.task_type_code}: ${label}`}
                    className="h-8 w-16 font-mono"
                    value={type.percent}
                    onChange={(e) =>
                      props.onChange((prev) => ({
                        ...prev,
                        task_types: (prev.task_types ?? []).map((item) =>
                          item.task_type_code === type.task_type_code ? { ...item, percent: number(e.target.value) } : item,
                        ),
                      }))
                    }
                  />
                </label>
              ))}
              {typesIssue && <span className="text-bad-fg">{t('plan.typesSum', { sum: typesIssue.sum })}</span>}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

export interface PlanEditorProps {
  childId: string;
}

interface PlanFormProps {
  childId: string;
  plan: Schema<'PlanDTO'>;
  catalog: Schema<'SubjectRead'>[];
  books: Schema<'BookRead'>[];
}

interface SubjectRowsProps {
  subject: Subject;
  count: number;
  catalog: Schema<'SubjectRead'> | undefined;
  issues: ReturnType<typeof validatePlan>;
  onChange: (change: (subject: Subject) => Subject) => void;
  onRemove: () => void;
}
