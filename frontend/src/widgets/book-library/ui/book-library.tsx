import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useBooks } from '@/entities/book';
import { subjectMeta } from '@/entities/subject';
import type { Schema } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { cn, gradeLabel, trackLabel } from '@/shared/lib';
import { Button, EmptyState, ErrorState, LoadingBlock } from '@/shared/ui';
import { BookDetail } from './book-detail';

type Scope = Schema<'BookScope'>;

export function BookLibrary(props: BookLibraryProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [scope, setScope] = useState<Scope>('all');
  const books = useBooks({ scope });
  const scopes: ScopeOption[] = [
    { value: 'all', label: t('books.scopeAll') },
    { value: 'family', label: t('books.scopeFamily') },
    { value: 'public', label: t('books.scopePublic') },
  ];

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(260px,340px)_1fr]">
      <section aria-label={t('books.list')} className="flex flex-col gap-2">
        <div role="group" aria-label={t('books.scope')} className="flex gap-1.5">
          {scopes.map((item) => (
            <Button
              key={item.value}
              size="sm"
              variant={scope === item.value ? 'default' : 'outline'}
              aria-pressed={scope === item.value}
              onClick={() => setScope(item.value)}
            >
              {item.label}
            </Button>
          ))}
        </div>
        {books.isLoading && <LoadingBlock rows={3} />}
        {books.isError && <ErrorState onRetry={() => books.refetch()} />}
        {books.data?.length === 0 && <EmptyState title={t('books.emptyList')} hint={t('books.emptyListHint')} />}
        {books.data?.map((book) => (
          <button
            key={book.id}
            type="button"
            onClick={() => navigate(`/books/${book.id}`)}
            className={cn(
              'flex flex-col gap-1.5 rounded-[14px] border bg-card p-3 text-left transition-colors hover:bg-subtle',
              props.selectedId === book.id && 'border-accent-line bg-accent-soft',
            )}
          >
            <span className="text-sm font-semibold">{book.title}</span>
            <span className="text-xs text-muted-foreground">
              {subjectMeta(book.subject_code).label} · {gradeLabel(book.grade)} · {trackLabel(book.track)} · {book.language}
            </span>
            <span className="flex flex-wrap gap-1.5 text-xs">
              <span
                className={cn(
                  'rounded-full px-2.5 py-0.5',
                  book.status === 'failed' ? 'bg-bad-soft text-bad-fg' : book.status === 'ready' ? 'bg-ok-soft text-ok-fg' : 'bg-warn-soft text-warn-fg',
                )}
              >
                {t(`books.status.${book.status}`)}
              </span>
              {book.status === 'importing' && book.pages_count > 0 && (
                <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-accent-fg">{t('books.reviewBadge')}</span>
              )}
              <span className="rounded-full bg-subtle px-2.5 py-0.5">{t(`plan.scope.${book.visibility}`)}</span>
            </span>
          </button>
        ))}
      </section>
      {props.selectedId ? <BookDetail key={props.selectedId} bookId={props.selectedId} /> : <p className="p-4 text-sm text-muted-foreground">{t('books.pickBook')}</p>}
    </div>
  );
}

export interface BookLibraryProps {
  selectedId: string | undefined;
}

interface ScopeOption {
  value: Scope;
  label: string;
}
