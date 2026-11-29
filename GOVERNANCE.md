# Governance

Xstarf StudyLab is maintained as an independent open-source project. It is not
merged with any other Xstarf repository, and it does not require one.

## Maintainers

Authorized maintainers of
[yongchunxiang0313/Xstarf-StudyLab](https://github.com/yongchunxiang0313/Xstarf-StudyLab)
may:

- Review and merge pull requests into `main`.
- Tag releases and publish release artifacts from those tags.
- Protect `main` so that everyone else contributes by pull request.
- Operate the public website. That operation is outside this repository and is not granted by a merge.

External contributors do not push to protected branches and do not receive
production credentials through the project.

## Review

A change is ready to merge when:

- It matches an issue or explains itself in the pull request.
- Tests that cover the change have been run, or the pull request explains why no test applies.
- Documentation that would otherwise be wrong has been updated.
- It does not include secrets or personal data.
- It keeps StudyLab installable on its own.

One maintainer approval is enough for a documentation or test change. A change
to authentication, migrations, or the release scripts needs a maintainer who
has read the affected operator document as well as the diff.

## Versions

Versions follow `vMAJOR.MINOR.PATCH`.

- PATCH: a fix that does not change the database schema or the API contract.
- MINOR: backward-compatible behavior, which may include a new migration.
- MAJOR: a break that operators must plan for.

The git tag is immutable and points at the product commit. Notes and checksums
may be added in a later commit. Tags are not moved. Publishing uses
`git push <remote> <tag>`, never `--mirror` and never a force push of `main`.

## Decisions

Technical disagreements are resolved by a maintainer after the discussion on
the issue or pull request. The written reason stays on that thread.

The nonprofit-oriented mission in the README is a statement of intent. It does
not create a board, a charity, or a tax status. Financial rules, while funding
is inactive, are in `FINANCIAL_TRANSPARENCY.md`.
