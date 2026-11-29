# StudyLab server edition — operations

All commands run from the deployment root: the repository checkout, or the unpacked release
bundle `xstarf-studylab-server-<version>/`, which has the same layout. They operate on the
instance selected by the environment (default `xstarf-studylab-server`). With an env file,
export it first: `set -a; . ./production.env; set +a`.

```sh
C="docker compose -f infrastructure/deployment/compose/server.compose.yaml"
```

## Accounts

Registration is closed. The operator creates every account, including the owner's:

```sh
$C exec api python -m api.cli create-user owner@xstarf.ai --name "Owner"   # prompts for the password twice
printf '%s\n' "$PASSWORD" | $C exec -T api python -m api.cli create-user user@example.com   # non-interactive
$C exec api python -m api.cli disable-user user@example.com                # blocks sign-in, ends sessions
$C exec api python -m api.cli set-password user@example.com                # prompts twice; never prints the password
```

There are no roles: every account has the same capabilities over its own data. Users change
their own password in Account. When email delivery is working, a forgotten password is reset
from **Forgot password?** on the sign-in page. The link is single-use and signs every session
out.

When real email cannot be delivered, an administrator who already has shell access on the host
recovers an **existing** account with `set-password`. Identify the account by the email it was
created with. To see addresses and usernames only:

```sh
$C exec postgres psql -U studylab -d studylab -c \
  "select email, username, display_name, is_active from users order by created_at"
```

Then, on the host, not in a recorded shell history if it can be avoided:

```sh
$C exec api python -m api.cli set-password user@example.com
```

The command prompts for the new password twice (or reads one line from stdin). It stores an
Argon2id hash, signs every session out, and prints the email address only. It does not print
the password, the hash, or a recovery token. Tell the account holder the new password through
a channel outside StudyLab. Do not run this against production unless the owner has asked for
that account to be recovered. Creating a second account does not recover the first account's
courses.

## Health

| Endpoint (through the web port) | Meaning |
| --- | --- |
| `GET /healthz` → `200 ok` | nginx is serving (liveness of `web`) |
| `GET /api/health` → `{"status":"ok"}` | API process is up |
| `GET /api/health/ready` → 200 / 503 | Database reachable, schema at the expected Alembic revision, file storage writable |

Every container has a Docker health check. `docker compose ... up -d --wait` returns only when
all of them are healthy and the migration has completed. Logs: `$C logs -f api worker web`
(json-file driver, 3 × 10 MB per container).

## Backups

`infrastructure/operations/backup.sh [PARENT_DIR]` (default `var/backups/`) writes
`studylab-<instance>-<UTC time>/`:

| File | Content |
| --- | --- |
| `database.dump` | `pg_dump --format=custom` of the whole database |
| `storage.tar` | All uploaded files, with their permissions |
| `inventory.json` | Row count of every table, plus SHA-256 verification of every stored file against its database record, taken at backup time |
| `manifest.json` | Instance, API image and version, Alembic revision, PostgreSQL version |
| `SHA256SUMS` | Checksums of the four files |

The API and worker are stopped while the database is dumped and the files are archived, so
records and files match exactly. They are restarted automatically, even if the backup fails.
The web container keeps serving, and API calls return 502 for those seconds. The script aborts
(non-zero exit) if any referenced file is missing or differs from its recorded SHA-256.

Backups contain every user's private data and password hashes. They are created with mode 700
and 600. Schedule `backup.sh` daily (cron or a systemd timer) and keep, for example, 14 daily
copies. Project 01 owns scheduling and retention on the host.

### Copying production backups to the workstation

Use the SSH access that Project 01 already manages; no new service or port is needed. From the
workstation:

```sh
rsync -a --chmod=D700,F600 -e ssh \
  <user>@<production-host>:/srv/xstarf-studylab/backups/studylab-xstarf-studylab-server-20261125T030000Z \
  ~/StudyLab-backups/
cd ~/StudyLab-backups/studylab-xstarf-studylab-server-20261125T030000Z && sha256sum -c SHA256SUMS
```

SSH encrypts the transfer. At rest on the workstation, keep the backups on an encrypted disk, or
encrypt each backup directory with an established tool such as
`tar -C <parent> -cf - <dir> | age -r <recipient> > <dir>.tar.age`. Do not put backups in
cloud-synced folders, Git, or release artifacts. Verify `SHA256SUMS` after every copy.

## Restore

`infrastructure/operations/restore.sh BACKUP_DIR` restores into an instance whose volumes are
**empty** and refuses otherwise. It never overwrites data. Steps:

1. Verify `SHA256SUMS`.
2. Start PostgreSQL only (a new volume initializes from the instance's secrets).
3. `pg_restore`.
4. Unpack the files into the storage volume.
5. Run the migration step so an older backup matches this version's schema.
6. Run `verify-storage` and compare row counts and file hashes with the backup's inventory, before
   the API and worker start. A queued extraction in the backup completes after the worker starts
   and then adds document chunks; that is the job finishing, and it is not compared as drift.
7. Start the full stack.

The images of the version that made the backup (or newer) must be loaded, and `init-secrets.sh`
must have run for the instance. Restored databases get the instance's password; the backup does
not carry credentials.

### Restore drill (verifies a backup without touching the primary instance)

```sh
infrastructure/operations/restore-drill.sh var/backups/studylab-xstarf-studylab-server-<time>
DRILL_EMAIL=owner@xstarf.ai DRILL_PASSWORD=... infrastructure/operations/restore-drill.sh <dir>   # also signs in
```

The drill creates instance `xstarf-studylab-drill`, with its own volumes, networks
(10.231.54.0/28 and 10.231.55.0/28), secrets under `var/drill/`, and port `127.0.0.1:18529`. It
restores into it, checks readiness through the web port (and optionally signs in), and then
deletes the instance (`--keep` keeps it for inspection). Run a drill after creating the first
production backup, and periodically after that.

### Disaster recovery on the production host

1. Stop the damaged instance: `$C down`. **Never use `down -v`.** Volumes are kept for analysis.
2. Choose a new instance name, for example `STUDYLAB_INSTANCE=xstarf-studylab-server-r1`, keeping
   the same port and subnets, and with a new `STUDYLAB_SECRETS_PATH`. Run `init-secrets.sh`.
3. Run `restore.sh <backup>` with that environment. The gateway keeps pointing at the same port.
4. After verification, the old volumes can be removed (`docker volume rm`) when no longer needed.

## Upgrade

1. Read the release notes. They state whether the version changes the database schema.
2. Run `backup.sh`, and run a restore drill of that backup.
3. Load the new images (`gunzip -c <image>.tar.gz | docker load`) and verify their checksums.
4. Set `STUDYLAB_VERSION=<new>` and run `$C up -d --wait`. The `migrate` service applies
   migrations before the new API and worker start, and `web` is replaced last. `--wait` fails if
   any container is unhealthy.
5. Check `/api/health/ready` and sign in.

Volumes are never recreated by an upgrade. Downtime is the time to recreate the containers
(seconds).

## Rollback

- **No schema change between the versions** (stated in the release notes): set
  `STUDYLAB_VERSION=<previous>` and run `$C up -d --wait`.
- **Schema changed:** do not run the old version against the migrated database. Alembic
  downgrades are not part of the supported procedure. Restore the pre-upgrade backup into a new
  instance with the previous version (see Disaster recovery). Data written after the backup is
  lost, so export it from the new version first if it matters.

## Moving from v0.1 (local-first) at the same hostname

The local-first edition kept data in each visitor's browser for that hostname. When the server
edition is served at the same hostname (`https://study.xstarf.ai`), signed-in users can import
that data in Settings → "Data saved in this browser". If the hostname changes, they must export
JSON from the old site first.
