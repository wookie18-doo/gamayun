import { render, screen } from '@testing-library/react';
import { useLocation } from 'react-router-dom';
import { sessionAtom } from '@/shared/model';
import { configureTestApi, createTestEnv } from '@/shared/testing';
import { AppRoutes } from './router';

function Where() {
  return <div data-testid="where">{useLocation().pathname}</div>;
}

function renderAt(path: string, session: 'anonymous' | 'authenticated') {
  configureTestApi(null);
  const env = createTestEnv(path);
  env.store.set(sessionAtom, session);
  render(
    <>
      <AppRoutes />
      <Where />
    </>,
    { wrapper: env.Wrapper },
  );
}

describe('routing', () => {
  it('redirects anonymous users from /week to /login', () => {
    renderAt('/week', 'anonymous');
    expect(screen.getByTestId('where')).toHaveTextContent('/login');
  });

  it('shows not-found for unknown paths', () => {
    renderAt('/nope', 'anonymous');
    expect(screen.getByText('Страница не найдена')).toBeInTheDocument();
  });
});
