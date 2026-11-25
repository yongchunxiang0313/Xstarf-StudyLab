# services/ — deterministic business capabilities

Framework-independent domain logic for the server edition: identity, courses, materials,
document processing, flashcards, study and review, quizzes, analytics, and backup/restore.
Services receive an authenticated user and a database session and enforce ownership.

Not used by the local-first edition (v0.1.x); its domain rules live in
`apps/web/src/features/studylab/model.ts` and run in the browser.
