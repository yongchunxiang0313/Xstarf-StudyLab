# Source audit — imported Lovable StudyLab

Audited: 2026-11-24.

| Item | Value |
| --- | --- |
| Archive | `~/Downloads/xstarf-studylab.zip` |
| Archive SHA256 | `807945014e273c8fc92cc2e989c7422e43ecd5b93341141fb61b4783aaa9f6b0` |
| Contents | 99 files, 528,192 bytes uncompressed |
| Safety checks | No absolute paths, no `..` components, no symlinks |
| Baseline commit | `59a02db` — archive extracted unchanged into `apps/web/` |
| Lovable template | `tanstack_start_ts_current` (`.lovable/project.json`) |

## Framework and dependencies

- **TanStack Start 1.168** (React 19, TanStack Router 1.170 file routes, Vite 8 / Rolldown).
- Tailwind CSS 4, shadcn/ui (Radix primitives), lucide-react icons, sonner toasts.
- zod 4 (schema validation), papaparse (CSV), recharts (installed, not used by StudyLab pages).
- Package manager: **Bun** (`bun.lock` text lockfile, `bunfig.toml` with a 24-hour minimum
  release age). The README's `npm i` instructions were Lovable boilerplate.
- Tests: Vitest 4 + jsdom + Testing Library. 16 tests (15 domain rules, 1 routing).
- Build wrapper: `@lovable.dev/vite-tanstack-config` 2.27.2, which adds standard plugins and
  forces a Nitro **Cloudflare Worker** build (`wrangler.json`). Not deployable to EC2 as-is.

## Routes and modules

All eight modules are top-level file routes under `src/routes/`, each rendering a page from
`src/features/studylab/` inside the shared `LabShell` sidebar layout.

| Route | Module | Implementation |
| --- | --- | --- |
| `/` | Overview | Stats, study banner, two course cards, recent activity, 7-day review chart |
| `/courses` | My Courses | Create/edit/delete courses; per-course mastery and topic decks |
| `/materials` | Course Materials | Paste or import TXT notes; save/edit/delete/view/download; extract cards; import card JSON/CSV |
| `/flashcards` | Flashcards | Search and filter; create/edit/delete; verify against source; per-card review history |
| `/study?course=` | Study Mode | Due/hard or all cards; flip; Got it / Need review; missed and Hard cards re-queued |
| `/quiz` | Quiz Mode | Multiple choice (same-course, same-topic distractors) or short answer; scored; incorrect-answer review |
| `/analytics` | Analytics | Mastery by course, topics to revisit, quiz history, learning history |
| `/settings` | Settings | JSON export/import, browser snapshot backup/restore, demo add/remove, reset |

## Storage

- Browser **`localStorage` only**. No IndexedDB, no cookies, no server persistence.
- `xstarf-studylab-v1` — the whole workspace as one JSON document (schema in `model.ts`):
  `{ version: 1, courses[], materials[], cards[], reviews[], quizzes[] }`.
- `xstarf-studylab-backup-v1` — optional same-format snapshot saved from Settings.
- First visit seeds an illustrative demo course (CMPS 512, 15 unverified cards, no activity).
- The backup/export file format is identical to the stored document and is validated by
  `parseBackup` (zod schema, duplicate-ID check, referential integrity of courses and cards).

## File upload and document parsing

- No server upload. Files are read in the browser with `File.text()`.
- Lecture notes: `.txt` / `text/plain` only, ≤ 5 MB, stored as text in the workspace JSON.
- Flashcards: `.json` or `.csv` (papaparse, header row) with `question`, `answer`, optional
  `topic`, `source`.
- Backups: `.json`, ≤ 20 MB.
- **No PDF, DOCX, PPTX, image, or OCR support exists.** Slide text must be pasted.

## Flashcard and quiz generation

- **Not AI.** `extractCandidates` is a deterministic line parser: `Q:`/`A:` line pairs and
  `Term: Definition` lines become candidates, each carrying its exact source line(s).
- Candidates are previewed, selected, and saved as unverified; verification is a manual
  confirmation against the source excerpt (disabled when no source exists).
- Quiz distractors are other answers from the same course and topic; with fewer than two,
  the question becomes short answer.
- Short-answer scoring compares after Unicode NFKC normalization, lowercasing, and removing
  every non-letter/digit character. No semantic or partial credit.

## Study, review, and analytics logic

- Each grade appends a review event `{cardId, correct, date}`.
- A card is **mastered** when its latest review is correct; **due** when never reviewed, last
  review incorrect, or last correct review ≥ 24 h old. Not a spaced-repetition scheduler.
- Session queue: an incorrect card is appended again; a Hard card returns once even if correct.
- Quiz completion records a quiz attempt and one review event per question.
- All statistics are derived from cards, reviews, and quizzes; nothing is fabricated.

## External APIs and cloud dependencies

- Runtime: **Google Fonts** stylesheet and font files (DM Sans, Manrope). Fonts fall back to
  the system sans-serif when unreachable.
- Lovable editor hooks (`window.__lovableEvents`, `__lovableReportRuntimeError`) — no-ops
  outside the Lovable editor; removed.
- No Supabase, no Lovable Cloud, no AI gateway, no analytics, no payment, no authentication.

## Functional vs simulated

Functional in the browser: all eight modules listed above, TXT/CSV/JSON import, structured
extraction, verification, study queue, quiz scoring, analytics, JSON export/import, snapshot
backup/restore, demo add/remove, reset.

Labeled but not real capabilities (copy only, accurate): "Private by default", "Saved on this
browser". There are **no simulated features** pretending to call a server or AI; the UI already
states "Local extraction, not generative AI".

Not implemented: accounts, synchronization, multi-device storage, binary document parsing,
AI generation, spaced-repetition scheduling beyond the 24-hour rule.

## Confirmed defects fixed for v0.1.0-local-first

1. **Hosting portability** — the build targeted Cloudflare Workers only. Replaced the Lovable
   Vite wrapper with an explicit Vite config and TanStack Start SPA mode, producing static files.
2. **Unreadable saved data could be overwritten.** When `xstarf-studylab-v1` failed validation
   the app said it "has not been overwritten", but the first edit replaced it. The original is
   now preserved under `xstarf-studylab-v1-unreadable` before any write (regression test added).
3. Lovable heart favicon replaced with the official Xstarf `favicon.svg` (byte-identical to the
   asset in the Xstarf projects, SHA256 `6b36510c…ba5e3f`).

## Browser verification of the v0.1.0-local-first container

Run against the production image on `http://127.0.0.1:18510` in Chromium. All 16 checks passed:
first load with the demo course; direct load and reload of every route plus the 404 page; course
create/edit; material save and extraction; CSV import; card edit and verification; study session
with re-queued missed card; quiz scoring (1 of 3 = 33 %) and incorrect-answer review; analytics;
persistence across reload; snapshot backup, reset, and restore; JSON import (valid and invalid
version); JSON export; demo removal; mobile navigation at 390×844. No CSP violations or page
errors were recorded; Google Fonts loaded.

Cosmetic issues observed, inherited from the imported source and left unchanged:

- Singular/plural wording ("1 candidates", "Add 1 cards", "1 quizzes").
- The 404 page keeps the generic "Xstarf StudyLab" tab title.
- The mobile "Open navigation" button has no `aria-expanded` and does not move focus into the
  drawer.

Introduced by static hosting: on a direct load of a deep link, the prerendered shell briefly
highlights "Overview" in the sidebar (main content is empty) until the client router hydrates.
