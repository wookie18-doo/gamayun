# Gamayun frontend

Web panel for parents: weekly plan, review of submissions, task base, family
and invites. React 19 + TypeScript, Vite, Tailwind CSS 4, shadcn/ui.

## Scripts

- `npm start` - dev server on http://localhost:3000, proxies `/api` to the backend
- `npm run build` - production build into `build/`
- `npm test` - Vitest (unit and page tests with MSW)
- `npm run lint` - ESLint, must exit 0 with no warnings
- `npm run typecheck` - `tsc --noEmit` under `strict`
- `npm run api:types` - regenerate `src/shared/api/generated/schema.d.ts`
  from `docs/openapi.json`

## Environment

Copy `.env.example` to `.env`.

- `VITE_API_BASE` - API prefix as the browser sees it (default `/api`)
- `VITE_BACKEND_URI` - dev proxy target for `/api` (default `http://localhost:8000`)

## Refreshing the API contract

`docs/openapi.json` is a snapshot of the backend schema. Regenerate it from
the backend repo (its `.env` must be readable, or run from an empty dir):

```sh
cd backend && .venv/bin/python -c "import json; from app.main import app; print(json.dumps(app.openapi()))" > ../frontend/docs/openapi.json
cd ../frontend && npm run api:types
```

## Design reference

`node tools/extract-design.mjs` unpacks the six screens from
`Гамаюн — веб-панель.html` into `docs/design/` (git-ignored). The light theme
colours in the design export were lost, so the light palette in
`src/app/styles/tokens.css` is derived; the dark palette is exact.

## Container

The image is nginx with the static build; `/api/` is proxied to
`BACKEND_UPSTREAM`, so the browser sees one origin and CORS is not needed.

```sh
podman build -t gamayun_frontend .
podman run -p 8080:80 -e BACKEND_UPSTREAM=http://backend:8000 gamayun_frontend
```

## Architecture

See [docs/architecture.md](docs/architecture.md).
