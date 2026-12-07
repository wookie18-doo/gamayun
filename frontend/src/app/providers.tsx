import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Provider as JotaiProvider } from 'jotai';
import type { ReactNode } from 'react';
import { BrowserRouter } from 'react-router-dom';
import { appStore } from '@/shared/model';
import { Toaster } from '@/shared/ui';
import { EventBridge } from './event-bridge';

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

export function AppProviders(props: AppProvidersProps) {
  return (
    <JotaiProvider store={appStore}>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <EventBridge />
          {props.children}
          <Toaster />
        </BrowserRouter>
      </QueryClientProvider>
    </JotaiProvider>
  );
}

export interface AppProvidersProps {
  children: ReactNode;
}
