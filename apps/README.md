# apps/ — presentation layer

| Directory | Status |
| --- | --- |
| `web/` | StudyLab web application (TanStack Start, static SPA build). |
| `desktop/` | Reserved. No implementation. |
| `mobile/` | Reserved. No implementation. |

Presentation code talks to the system only through the HTTP contracts in `api/` (same-origin
`/api`). It never reaches services, the database, or storage directly.
