import { useQueryClient } from '@tanstack/react-query';
import { useSetAtom } from 'jotai';
import { useCallback } from 'react';
import { api } from '@/shared/api';
import type { Schema } from '@/shared/api';
import { sessionAtom } from '@/shared/model';
import { postLogin, postRegister } from '../api/session.api';

export function useAuth(): AuthApi {
  const setSession = useSetAtom(sessionAtom);
  const queryClient = useQueryClient();

  const login = useCallback(
    async (body: Schema<'LoginRequest'>) => {
      const tokens = await postLogin(body);
      api.tokens.set({ access: tokens.access_token, refresh: tokens.refresh_token ?? null });
      queryClient.clear();
      setSession('authenticated');
    },
    [queryClient, setSession],
  );

  const register = useCallback(
    async (body: Schema<'UserCreate'>) => {
      const payload = { ...body };
      if (!payload.invite_code) {
        delete payload.invite_code;
      }
      await postRegister(payload);
      await login({ email: body.email, password: body.password });
    },
    [login],
  );

  const logout = useCallback(() => {
    api.tokens.clear();
    queryClient.clear();
    setSession('anonymous');
  }, [queryClient, setSession]);

  return { login, register, logout };
}

export interface AuthApi {
  login: (body: Schema<'LoginRequest'>) => Promise<void>;
  register: (body: Schema<'UserCreate'>) => Promise<void>;
  logout: () => void;
}
