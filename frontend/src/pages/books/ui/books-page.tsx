import { Upload } from 'lucide-react';
import { useState } from 'react';
import { useParams } from 'react-router-dom';
import { can, useMe } from '@/entities/session';
import { UploadDialog } from '@/features/book-upload';
import { useTranslation } from '@/shared/i18n';
import { Button, Tabs, TabsContent, TabsList, TabsTrigger } from '@/shared/ui';
import { BookLibrary } from '@/widgets/book-library';
import { ExerciseBase } from '@/widgets/exercise-base';

export function BooksPage() {
  const { t } = useTranslation();
  const { bookId } = useParams();
  const me = useMe();
  const [uploading, setUploading] = useState(false);
  return (
    <>
      <header className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-[28px] font-bold tracking-tight">{t('books.title')}</h1>
        {can(me.data?.role, 'content:manage') && (
          <Button onClick={() => setUploading(true)}>
            <Upload className="size-[18px]" />
            {t('books.upload')}
          </Button>
        )}
      </header>
      <Tabs defaultValue="books" className="gap-4">
        <TabsList>
          <TabsTrigger value="books">{t('books.tabBooks')}</TabsTrigger>
          <TabsTrigger value="base">{t('books.tabBase')}</TabsTrigger>
        </TabsList>
        <TabsContent value="books">
          <BookLibrary selectedId={bookId} />
        </TabsContent>
        <TabsContent value="base">
          <ExerciseBase />
        </TabsContent>
      </Tabs>
      {uploading && <UploadDialog onClose={() => setUploading(false)} />}
    </>
  );
}
