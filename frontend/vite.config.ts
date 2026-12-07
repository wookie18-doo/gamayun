import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import path from 'node:path';
import { loadEnv } from 'vite';
import { defineConfig } from 'vitest/config';

const config = defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_');
  const backend = env.VITE_BACKEND_URI || 'http://localhost:8000';
  return {
    plugins: [react(), tailwindcss()],
    envPrefix: ['VITE_'],
    resolve: { alias: { '@': path.resolve('src') } },
    build: { outDir: 'build' },
    server: {
      port: 3000,
      host: true,
      proxy: { '/api': { target: backend, changeOrigin: true } },
    },
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: ['src/shared/testing/setup.ts'],
      include: ['src/**/*.test.{ts,tsx}', 'tools/**/*.test.ts'],
      pool: 'forks',
    },
  };
});

export default config;
