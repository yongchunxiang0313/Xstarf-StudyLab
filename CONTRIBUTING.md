# Contributing to Xstarf StudyLab

Thank you for helping. The project welcomes students, educators, researchers,
developers, universities, and organizations.

## How to contribute

1. Fork [yongchunxiang0313/Xstarf-StudyLab](https://github.com/yongchunxiang0313/Xstarf-StudyLab).
2. Create a branch from the current `main`.
3. Keep the change focused. A bug fix, a documentation fix, and a feature belong in separate pull requests.
4. Open a pull request against `main` and fill in the template.
5. A maintainer reviews it. Direct pushes to protected branches are limited to authorized maintainers.

Issues are welcome for bugs, feature requests, and documentation gaps. Use the
templates in `.github/ISSUE_TEMPLATE`.

## What to include

- A description of the behavior before and after.
- Tests for a code change. Backend tests live in `tests/` and run with `make api-test`. Web tests run with `make web-test`.
- Documentation when the operator or a contributor would otherwise guess.
- No secrets, no production data, and no student records.

## What not to change casually

- Do not redesign a working page in order to clean it up.
- Do not add another Xstarf product as a required dependency. StudyLab must install and run on its own.
- Do not open registration or enable email in a committed environment example.
- Do not add a payment or donation mechanism. Funding is described in `FUNDING.md` and is not active.
- Do not rewrite published git history.

## License of contributions

By submitting a contribution you agree that it is licensed under the Apache License 2.0,
which already covers this repository. See `LICENSE`. Do not submit code you do not have
the right to license that way.

## Conduct

`CODE_OF_CONDUCT.md` applies to issues, pull requests, and any other project space.

## Security reports

Do not file a public issue for a vulnerability. Follow `SECURITY.md`.

## Releases

Maintainers tag versions as `vX.Y.Z`. The tag points at the product commit.
Release notes and checksums may be recorded in a later commit. Do not move an
existing tag. See `GOVERNANCE.md`.
