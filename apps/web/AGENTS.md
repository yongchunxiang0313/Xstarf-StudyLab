## Application architecture
- Server edition (v0.2+): all learning data comes from the same-origin `/api` through the typed client in `api.ts`; the shared React context (`store.tsx`) holds the server workspace and never falls back to browser storage or demo data. Browser `localStorage` is only read when the user explicitly imports it in Settings, and is never modified. Schema-validated backup parsing stays in `model.ts`.
- Use top-level TanStack leaf routes for each workspace section and a shared root shell; this keeps navigation and page metadata independently addressable.
- Derive all counts and analytics from cards, reviews, and quiz attempts; initial demonstration records must not fabricate learning activity.
- The build is a static SPA (TanStack Start SPA mode). Do not reintroduce a hosting-specific server preset; the release must stay deployable as plain static files.

## Engineering identity and maintenance
These rules apply to the whole Xstarf StudyLab repository. They sit alongside the application architecture above.

- Author new commits as **Xstarf Engineering**, using the repository Git identity and the owner's GitHub noreply address `298661136+yongchunxiang0313@users.noreply.github.com`. Keep the GitHub account `yongchunxiang0313` as the repository owner.
- Do not add a Cursor co-author trailer. Commit Attribution is off in Cursor. Keep human and tool contributions accurate, and keep attribution that the Apache-2.0 license requires.
- Do not rewrite published commits, force-push, move or recreate tags, or change an existing GitHub Release.
- StudyLab stays an independent repository, product, and release. AIOS and other Xstarf products are optional integrations. Deterministic operation must not depend on them.
- Keep the Apache-2.0 license, public-benefit mission, community governance, contribution guidelines, security policy, and financial transparency. Do not claim a registered nonprofit or tax-exempt status, and do not activate donations or payments.
- Do not change other Xstarf repositories, production, AWS, DNS, release tags, or the live site at `https://study.xstarf.ai`.
