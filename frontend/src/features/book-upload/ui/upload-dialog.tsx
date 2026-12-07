import { useState } from 'react';
import { useUploadBook } from '@/entities/book';
import { useSubjects } from '@/entities/subject';
import type { Schema } from '@/shared/api';
import { errorMessage } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import { publishToast } from '@/shared/lib';
import { Button, Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, FormField, Input, NativeSelect } from '@/shared/ui';

const GRADES = ['preschool', 'g1', 'g2', 'g3', 'g4', 'g5', 'g6', 'g7'];

export function UploadDialog(props: UploadDialogProps) {
  const { t } = useTranslation();
  const subjects = useSubjects();
  const upload = useUploadBook();
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [author, setAuthor] = useState('');
  const [subject, setSubject] = useState('');
  const [grade, setGrade] = useState<Schema<'Grade'>>('g2');
  const [track, setTrack] = useState<Schema<'Track'>>('regular');
  const [language, setLanguage] = useState<Schema<'Language'>>('ru');
  const [error, setError] = useState<string | null>(null);

  const ready = file !== null && title.trim() !== '' && subject !== '';
  const submit = async () => {
    if (!file) {
      return;
    }
    setError(null);
    try {
      await upload.mutateAsync({ file, title: title.trim(), subject, grade, track, language, author: author.trim() || undefined });
      publishToast({ kind: 'success', message: t('books.uploaded') });
      props.onClose();
    } catch (cause) {
      setError(errorMessage(cause, t('books.saveFailed')));
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('books.uploadTitle')}</DialogTitle>
        </DialogHeader>
        <div className="flex flex-col gap-3">
          <FormField id="up-file" label={t('books.file')}>
            <Input id="up-file" type="file" accept=".pdf,image/*" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
          </FormField>
          <FormField id="up-title" label={t('books.bookTitle')}>
            <Input id="up-title" value={title} onChange={(event) => setTitle(event.target.value)} />
          </FormField>
          <FormField id="up-author" label={t('books.author')}>
            <Input id="up-author" value={author} onChange={(event) => setAuthor(event.target.value)} />
          </FormField>
          <FormField id="up-subject" label={t('books.subject')}>
            <NativeSelect id="up-subject" className="w-full" value={subject} onChange={(event) => setSubject(event.target.value)}>
              <option value="">—</option>
              {subjects.data?.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.name}
                </option>
              ))}
            </NativeSelect>
          </FormField>
          <div className="grid grid-cols-3 gap-3">
            <FormField id="up-grade" label={t('books.grade')}>
              <NativeSelect id="up-grade" className="w-full" value={grade} onChange={(event) => setGrade(event.target.value as Schema<'Grade'>)}>
                {GRADES.map((item) => (
                  <option key={item} value={item}>
                    {item === 'preschool' ? t('week.preschool') : t('week.grade', { n: item.slice(1) })}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="up-track" label={t('books.track')}>
              <NativeSelect id="up-track" className="w-full" value={track} onChange={(event) => setTrack(event.target.value as Schema<'Track'>)}>
                <option value="regular">{t('week.regular')}</option>
                <option value="olympiad">{t('week.olympiad')}</option>
              </NativeSelect>
            </FormField>
            <FormField id="up-language" label={t('books.language')}>
              <NativeSelect id="up-language" className="w-full" value={language} onChange={(event) => setLanguage(event.target.value as Schema<'Language'>)}>
                <option value="ru">ru</option>
                <option value="sl">sl</option>
                <option value="en">en</option>
              </NativeSelect>
            </FormField>
          </div>
          {error && (
            <p role="alert" className="text-sm text-bad-fg">
              {error}
            </p>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={props.onClose}>
            {t('common.cancel')}
          </Button>
          <Button onClick={submit} disabled={!ready || upload.isPending}>
            {t('books.uploadSubmit')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export interface UploadDialogProps {
  onClose: () => void;
}
