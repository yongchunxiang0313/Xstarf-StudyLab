# Security

## Supported versions

| Version | Status |
| --- | --- |
| 0.3.2 | Current release. Security fixes belong here or in a later patch. |
| 0.3.1 and earlier | Historical. They are kept so older artifacts stay reproducible. |

The website [https://study.xstarf.ai](https://study.xstarf.ai) is operated
separately. A commit in this repository does not change that site.

## Reporting a vulnerability

Please report privately.

1. Open a private security advisory on
   [yongchunxiang0313/Xstarf-StudyLab](https://github.com/yongchunxiang0313/Xstarf-StudyLab/security/advisories/new).
2. Describe the behavior, the version, and the impact.
3. Include a proof of concept only to the extent a maintainer needs in order to reproduce it. Do not include live passwords, tokens, or personal data.

There is no public bug-bounty program. Please allow maintainers a reasonable
time to confirm and fix the issue before you describe it in public.

If you cannot use GitHub advisories, contact a repository maintainer through a
channel you already share with them. Do not open a public issue for an unfixed
vulnerability.

## What the software already does

- Passwords are stored with Argon2id.
- Session cookies are HttpOnly. Secure is on unless an operator explicitly turns it off for a local HTTP lab.
- Browser mutations are checked for the request origin and a CSRF token.
- Verification and password-reset tokens are random, stored as hashes, and single-use.
- Registration is closed by default. It cannot be opened while the email provider is disabled.
- The file email provider is refused when the environment is production.
- Operator password changes read the new password from a prompt or stdin and do not print it.

## What you should not commit

Secrets, private keys, production environment files, database dumps, mail
captures, and student records. `.gitignore` excludes `.env`, `var/`, `releases/`,
and `.scratch/`. A history scan before publication found no credentials. Do not
put a live host inventory into a new commit.
