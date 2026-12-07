import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Schema } from '@/shared/api';
import {
  bulkApprove,
  exerciseKeys,
  fetchExercises,
  fetchTranslations,
  patchExercise,
  postGenerate,
  putExerciseMedia,
  removeExerciseMedia,
  postTranslation,
  postVariant,
  rejectExercises,
  removeExercise,
} from '../api/exercise.api';
import type { ExerciseFilters } from '../api/exercise.api';

export function useExercises(filters: ExerciseFilters, enabled = true) {
  return useQuery({ queryKey: exerciseKeys.list(filters), queryFn: () => fetchExercises(filters), enabled });
}

function useInvalidating<V, R>(fn: (vars: V) => Promise<R>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: fn, onSuccess: () => queryClient.invalidateQueries({ queryKey: exerciseKeys.all }) });
}

export function useUpdateExercise() {
  return useInvalidating((vars: UpdateExerciseVars) => patchExercise(vars.id, vars.body));
}

export function useDeleteExercise() {
  return useInvalidating(removeExercise);
}

export function useRejectExercises() {
  return useInvalidating(rejectExercises);
}

export function useBulkApprove() {
  return useInvalidating(bulkApprove);
}

export function useReplaceExerciseMedia() {
  return useInvalidating((vars: ReplaceMediaVars) => putExerciseMedia(vars.id, vars.files));
}

export function useDeleteExerciseMedia() {
  return useInvalidating(removeExerciseMedia);
}

export function useGenerateExercises() {
  return useInvalidating(postGenerate);
}

export function useCreateVariant() {
  return useInvalidating((vars: VariantVars) => postVariant(vars.id, vars.body));
}

export function useTranslateExercise() {
  return useInvalidating((vars: TranslateVars) => postTranslation(vars.id, vars.language));
}

export function useExerciseTranslations(id: string | null) {
  return useQuery({
    queryKey: exerciseKeys.translations(id ?? ''),
    queryFn: () => fetchTranslations(id ?? ''),
    enabled: id !== null,
  });
}

export interface UpdateExerciseVars {
  id: string;
  body: Schema<'app__api__v1__exercises__schema__ExerciseUpdate'>;
}

export interface VariantVars {
  id: string;
  body: Schema<'VariantRequest'>;
}

export interface TranslateVars {
  id: string;
  language: string;
}

export interface ReplaceMediaVars {
  id: string;
  files: File[];
}
