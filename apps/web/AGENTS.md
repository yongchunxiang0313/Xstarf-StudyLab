## Application architecture
- Keep learning-domain operations in a browser-safe library with schema-validated backups; shared React context persists local state after hydration so SSR remains consistent.
- Use top-level TanStack leaf routes for each workspace section and a shared root shell; this keeps navigation and page metadata independently addressable.
- Derive all counts and analytics from cards, reviews, and quiz attempts; initial demonstration records must not fabricate learning activity.
- The build is a static SPA (TanStack Start SPA mode). Do not reintroduce a hosting-specific server preset; the release must stay deployable as plain static files.
