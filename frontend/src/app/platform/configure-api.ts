import { configureApi, createHttpClient } from '@/shared/api';
import { appStore, sessionAtom } from '@/shared/model';
import { localTokenStorage } from '@/shared/platform';

export function configureWebApi(): void {
  const base = import.meta.env.VITE_API_BASE ?? '/api';
  configureApi(
    createHttpClient({
      baseUrl: base,
      storage: localTokenStorage,
      onSessionExpired: () => appStore.set(sessionAtom, 'anonymous'),
    }),
  );
  appStore.set(sessionAtom, localTokenStorage.get() ? 'authenticated' : 'anonymous');
}
