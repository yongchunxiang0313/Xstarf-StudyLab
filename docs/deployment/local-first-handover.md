# Xstarf StudyLab v0.1.0-local-first — deployment specification (handover to Project 01)

StudyLab owns the build and the artifact. Project 01 (Xstarf Infrastructure) owns placement on
the shared AWS EC2 host, TLS, DNS, and the public gateway. StudyLab does not touch any of those.

## What this release is

A static single-page application. There is **no backend, no database, no accounts, and no
server-side storage**. Every visitor's courses, materials, flashcards, reviews, and quizzes are
stored in that visitor's own browser (`localStorage`, per origin). Nothing is synchronized
across devices or browsers. Clearing site data erases it unless the user exported a backup.

Because data is per origin, **changing the public hostname later strands existing users' data**
in the old origin. Choose the final hostname before announcing the URL, and ask users to export
a backup (Settings → Export JSON) before any origin change.

## Artifacts

Delivered in `releases/v0.1.0-local-first/` (checksums in `SHA256SUMS`):

| File | Use |
| --- | --- |
| `xstarf-studylab-web-0.1.0-local-first.tar.gz` | Static site (`html/`), reference nginx config, CSP headers, this document |
| `xstarf-studylab-web-image-0.1.0-local-first.tar.gz` | `docker load` image `xstarf-studylab/web-local-first:0.1.0-local-first` |
| `release.json` | Version, Git commit, image ID |

Verify before use: `sha256sum -c SHA256SUMS`.

## Option A — container (recommended)

```sh
gunzip -c xstarf-studylab-web-image-0.1.0-local-first.tar.gz | docker load
docker run -d --name studylab-web --restart unless-stopped \
  --read-only --tmpfs /tmp:size=8m --tmpfs /var/cache/nginx:size=16m \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --memory 64m --cpus 0.5 \
  -p 127.0.0.1:18510:8080 xstarf-studylab/web-local-first:0.1.0-local-first
```

| Property | Value |
| --- | --- |
| Base image | `nginxinc/nginx-unprivileged:1.28-alpine` (pinned by digest), runs as UID 101 |
| Container port | `8080/tcp` (HTTP only; terminate TLS at the gateway) |
| Health check | `GET /healthz` → `200 ok` (built-in Docker `HEALTHCHECK`) |
| Volumes | None. Stateless; root filesystem can be read-only |
| Environment variables | None |
| Secrets | None |
| Resources | ~5 MB RAM idle, 64 MB limit is ample; 0.5 CPU; image ~50 MB |
| Outbound network | None from the server |

Alternatively, with the source tree: `docker compose -f infrastructure/deployment/compose/local-first.compose.yaml up -d --build`
(binds `127.0.0.1:${STUDYLAB_LOCAL_FIRST_PORT:-18510}`).

## Option B — static files behind an existing web server

Serve `html/` as the document root with these rules (see `nginx/studylab.conf`):

1. `/healthz` → 200 (optional).
2. `/assets/*` → serve file or 404; `Cache-Control: public, max-age=31536000, immutable`.
3. Any other path with a file extension → serve file or **404** (never the HTML shell).
4. Every other path (`/`, `/courses`, `/study?course=…`, unknown routes) → `html/_shell.html`
   with `Cache-Control: no-cache`. The client router renders the page, including its own 404.
5. Apply the headers in `nginx/security-headers.inc`. The CSP pins the SHA-256 hashes of the
   inline bootstrap scripts of this exact build; regenerate it if `html/` is rebuilt.

The application must be served at the **root path** of its hostname (asset URLs are absolute
`/assets/...`). Sub-path hosting is not supported in this release.

## Gateway requirements (Project 01)

- HTTPS termination and HTTP→HTTPS redirect at the gateway.
- Do not strip or override `Content-Security-Policy`. If the gateway adds HSTS, that is fine.
- No sticky sessions, no WebSocket, no request-body size needs (no uploads reach the server).
- Compression at the gateway is optional; nginx already gzips text assets.

## External runtime requirements (visitor browsers)

- Google Fonts: `https://fonts.googleapis.com` (CSS) and `https://fonts.gstatic.com` (fonts).
  If blocked, the UI falls back to the system sans-serif font; functionality is unaffected.
- A browser with `localStorage` enabled. Private/incognito windows lose data on close.

## Rollback

Stateless: re-run the previous image tag or restore the previous `html/` directory. User data
lives in browsers and is unaffected by rollbacks, provided the origin (hostname) is unchanged.

## Smoke test after deployment

```sh
curl -fsS https://<host>/healthz
curl -fsS -o /dev/null -w '%{http_code}\n' https://<host>/courses          # 200
curl -s  -o /dev/null -w '%{http_code}\n' https://<host>/missing.js        # 404
curl -sI https://<host>/ | grep -i content-security-policy
```

Then in a browser: open `/`, create a course, refresh, and confirm it persists.
