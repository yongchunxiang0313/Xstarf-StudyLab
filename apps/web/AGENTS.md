## Application architecture
- Server edition (v0.2+): all learning data comes from the same-origin `/api` through the typed client in `api.ts`; the shared React context (`store.tsx`) holds the server workspace and never falls back to browser storage or demo data. Browser `localStorage` is only read when the user explicitly imports it in Settings, and is never modified. Schema-validated backup parsing stays in `model.ts`.
- Use top-level TanStack leaf routes for each workspace section and a shared root shell; this keeps navigation and page metadata independently addressable.
- Derive all counts and analytics from cards, reviews, and quiz attempts; initial demonstration records must not fabricate learning activity.
- The build is a static SPA (TanStack Start SPA mode). Do not reintroduce a hosting-specific server preset; the release must stay deployable as plain static files.
