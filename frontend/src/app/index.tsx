import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { applyTheme, readTheme } from '@/shared/config';
import { initI18n } from '@/shared/i18n';
import './styles/index.css';
import { configureWebApi } from './platform/configure-api';
import { AppProviders } from './providers';
import { AppRoutes } from './router';

configureWebApi();
initI18n();
applyTheme(readTheme());

createRoot(document.getElementById('root') as HTMLElement).render(
  <StrictMode>
    <AppProviders>
      <AppRoutes />
    </AppProviders>
  </StrictMode>,
);
