import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createStore, Provider } from 'jotai';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { initI18n } from '@/shared/i18n';

export function createTestEnv(path = '/') {
  initI18n();
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const store = createStore();
  function Wrapper(props: WrapperProps) {
    return (
      <Provider store={store}>
        <QueryClientProvider client={queryClient}>
          <MemoryRouter initialEntries={[path]}>{props.children}</MemoryRouter>
        </QueryClientProvider>
      </Provider>
    );
  }
  return { Wrapper, queryClient, store };
}

export interface WrapperProps {
  children: ReactNode;
}
