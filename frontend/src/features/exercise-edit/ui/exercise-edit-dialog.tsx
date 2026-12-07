import { useState } from 'react';
import { useInvalidateBooks } from '@/entities/book';
import {
  answerInputFrom, buildAnswer, isMathType, isRetypable, rekeyBody, RETYPABLE_TYPES, supportsMultiple, textKeyOf,
  useUpdateExercise, validateAnswer,
} from '@/entities/exercise';
import type { AnswerInput, MathType } from '@/entities/exercise';
import { useSubjects } from '@/entities/subject';
import type { Schema } from '@/shared/api';
import { ApiError, errorMessage } from '@/shared/api';
import { useTranslation } from '@/shared/i18n';
import {
  Button, Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, FormField, Input, NativeSelect, Switch, Textarea,
} from '@/shared/ui';
import { ExerciseMedia, useExerciseMedia } from './exercise-media';

type UpdateBody = Schema<'app__api__v1__exercises__schema__ExerciseUpdate'>;

export function ExerciseEditDialog(props: ExerciseEditDialogProps) {
  const { exercise } = props;
  return isRetypable(exercise) ? <TypedForm {...props} /> : <TextForm {...props} />;
}

function TypedForm(props: ExerciseEditDialogProps) {
  const { t } = useTranslation();
  const { exercise } = props;
  const update = useUpdateExercise();
  const media = useExerciseMedia(props.exercise);
  const invalidateBooks = useInvalidateBooks();
  const catalog = useSubjects().data?.find((item) => item.code === 'math');
  const original = exercise.task_type_code as MathType;
  const originalKey = textKeyOf(exercise.body);
  const originalText = String(exercise.body[originalKey] ?? '');
  const [type, setType] = useState<MathType>(original);
  const [text, setText] = useState(originalText);
  const [level, setLevel] = useState(String(exercise.level));
  const [prefill, setPrefill] = useState(() => answerInputFrom(original, exercise.answer));
  const [input, setInput] = useState<AnswerInput>(prefill.input);
  const [error, setError] = useState<string | null>(null);
  const retyped = type !== original;
  const issue = validateAnswer(type, input);
  const answer = buildAnswer(type, input);

  const changeType = (next: MathType) => {
    const fresh = answerInputFrom(next, exercise.answer);
    setType(next);
    setPrefill(fresh);
    setInput(fresh.input);
  };
  const pick = (change: Partial<AnswerInput>) => setInput((prev) => ({ ...prev, ...change }));

  const submit = async () => {
    const body: UpdateBody = { level: Number(level) };
    if (retyped) {
      body.task_type_code = type;
      body.body = rekeyBody(type, text);
    } else if (text !== originalText) {
      body.body = { ...exercise.body, [originalKey]: text };
    }
    if (answer) {
      body.answer = answer;
    }
    setError(null);
    try {
      const saved = await update.mutateAsync({ id: media.id, body });
      await invalidateBooks();
      props.onSaved?.(saved);
      props.onClose();
    } catch (cause) {
      setError(cause instanceof ApiError && cause.status === 409 ? t('books.retypeApproved') : errorMessage(cause, t('books.saveFailed')));
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('books.editTitle')}</DialogTitle>
        </DialogHeader>
        <ExerciseMedia media={media} />
        <FormField id="ex-type" label={t('books.taskType')}>
          <NativeSelect id="ex-type" className="w-full" value={type} onChange={(e) => isMathType(e.target.value) && changeType(e.target.value)}>
            {RETYPABLE_TYPES.map((code) => (
              <option key={code} value={code}>
                {catalog?.task_types.find((item) => item.code === code)?.name ?? code}
              </option>
            ))}
          </NativeSelect>
        </FormField>
        <FormField id="ex-text" label={t('week.editText')}>
          <Textarea id="ex-text" rows={4} value={text} onChange={(event) => setText(event.target.value)} />
        </FormField>
        <AnswerFields type={type} input={input} issue={issue} onChange={pick} />
        {prefill.dropped && <p className="text-xs text-muted-foreground">{t('books.answerDropped')}</p>}
        {retyped && !answer && <p className="text-xs text-warn-fg">{t('books.answerLater')}</p>}
        <FormField id="ex-level" label={t('week.editLevel')}>
          <Input id="ex-level" type="number" min={1} value={level} onChange={(event) => setLevel(event.target.value)} />
        </FormField>
        {error && (
          <p role="alert" className="text-sm text-bad-fg">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={props.onClose}>
            {t('common.cancel')}
          </Button>
          <Button onClick={submit} disabled={update.isPending || !text.trim() || issue !== null}>
            {t('common.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function AnswerFields(props: AnswerFieldsProps) {
  const { t } = useTranslation();
  const { type, input, issue } = props;
  const message = issue === 'integer' ? t('books.invalidInteger') : issue === 'number' ? t('books.invalidNumber') : undefined;
  const many = supportsMultiple(type) && input.multiple;
  const hint = type === 'logic' ? t('books.itemsHint') : t('books.allRequiredHint');
  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-2 gap-3">
        <div className={many || type === 'logic' || type === 'expression' ? 'col-span-2' : undefined}>
          <FormField id="ex-answer" label={t('week.editAnswer')} error={message}>
            {many || type === 'logic' ? (
              <Textarea id="ex-answer" rows={many ? 4 : 2} value={input.text} onChange={(e) => props.onChange({ text: e.target.value })} />
            ) : type === 'expression' ? (
              <Textarea id="ex-answer" rows={3} value={input.value} onChange={(e) => props.onChange({ value: e.target.value })} />
            ) : (
              <Input id="ex-answer" value={input.value} onChange={(e) => props.onChange({ value: e.target.value })} />
            )}
          </FormField>
        </div>
        {type === 'geometry' && (
          <FormField id="ex-unit" label={t('books.unit')}>
            <Input id="ex-unit" value={input.unit} onChange={(e) => props.onChange({ unit: e.target.value })} />
          </FormField>
        )}
      </div>
      {supportsMultiple(type) && (
        <label className="flex items-center gap-2 text-sm">
          <Switch checked={input.multiple} onCheckedChange={(value) => props.onChange({ multiple: value })} aria-label={t('books.multiple')} />
          {t('books.multiple')}
          {input.multiple && <span className="text-xs text-muted-foreground">{hint}</span>}
        </label>
      )}
    </div>
  );
}

function TextForm(props: ExerciseEditDialogProps) {
  const { t } = useTranslation();
  const update = useUpdateExercise();
  const media = useExerciseMedia(props.exercise);
  const invalidateBooks = useInvalidateBooks();
  const { exercise } = props;
  const key = textKeyOf(exercise.body);
  const [text, setText] = useState(String(exercise.body[key] ?? ''));
  const [answer, setAnswer] = useState(typeof exercise.answer?.text === 'string' ? exercise.answer.text : '');
  const [level, setLevel] = useState(String(exercise.level));
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    const body: UpdateBody = { body: { ...exercise.body, [key]: text }, level: Number(level) };
    if (answer.trim()) {
      // The backend reads needs_answer inside the answer as 'still unknown'
      const known = { ...(exercise.answer ?? {}) };
      delete known.needs_answer;
      body.answer = { ...known, text: answer.trim() };
    }
    setError(null);
    try {
      const saved = await update.mutateAsync({ id: media.id, body });
      await invalidateBooks();
      props.onSaved?.(saved);
      props.onClose();
    } catch (cause) {
      setError(errorMessage(cause, t('books.saveFailed')));
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('books.editTitle')}</DialogTitle>
        </DialogHeader>
        <ExerciseMedia media={media} />
        <FormField id="ex-text" label={t('week.editText')}>
          <Textarea id="ex-text" rows={4} value={text} onChange={(event) => setText(event.target.value)} />
        </FormField>
        <div className="grid grid-cols-2 gap-3">
          <FormField id="ex-answer" label={t('week.editAnswer')}>
            <Input id="ex-answer" value={answer} onChange={(event) => setAnswer(event.target.value)} />
          </FormField>
          <FormField id="ex-level" label={t('week.editLevel')}>
            <Input id="ex-level" type="number" min={1} value={level} onChange={(event) => setLevel(event.target.value)} />
          </FormField>
        </div>
        {error && (
          <p role="alert" className="text-sm text-bad-fg">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={props.onClose}>
            {t('common.cancel')}
          </Button>
          <Button onClick={submit} disabled={update.isPending || !text.trim()}>
            {t('common.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export interface ExerciseEditDialogProps {
  exercise: Schema<'ExerciseRead'>;
  onClose: () => void;
  onSaved?: (exercise: Schema<'ExerciseRead'>) => void;
}

interface AnswerFieldsProps {
  type: MathType;
  input: AnswerInput;
  issue: 'number' | 'integer' | null;
  onChange: (change: Partial<AnswerInput>) => void;
}
