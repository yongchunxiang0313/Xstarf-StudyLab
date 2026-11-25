# Xstarf StudyLab — web

The StudyLab web application: eight modules (Overview, My Courses, Course Materials,
Flashcards, Study Mode, Quiz Mode, Analytics, Settings) built with TanStack Start, React 19,
Tailwind CSS 4, and shadcn/ui. The production build is a static single-page application.

Bun is the package manager (`bun.lock`). The host does not need Bun; the repository wrapper
runs the pinned version in a container:

```sh
../../infrastructure/tooling/bun.sh install --frozen-lockfile
../../infrastructure/tooling/bun.sh run typecheck
../../infrastructure/tooling/bun.sh run test
../../infrastructure/tooling/bun.sh run build      # -> dist/client (static files, _shell.html)
```

Routing: every path that is not a file is served `dist/client/_shell.html`; the client router
renders the page. See `infrastructure/deployment/web/nginx/` for the reference server config.

Built with TanStack Start, TypeScript, React, Tailwind CSS, Radix UI, and shadcn/ui. The
original prototype was generated with Lovable; its history is in `docs/provenance/`.
