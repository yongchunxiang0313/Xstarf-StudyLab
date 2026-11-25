# infrastructure/ — databases, storage, compute, network, deployment, secrets

| Path | Purpose |
| --- | --- |
| `deployment/web/` | Web image Dockerfiles, nginx configs, CSP generator |
| `deployment/compose/` | Independent Docker Compose projects (loopback ports, isolated networks) |
| `release/` | Release artifact builders (build from Git tags only) |
| `tooling/` | Pinned toolchain wrappers (Bun in a container) |

Server-edition database, migrations, and storage adapters are added here in v0.2.x.
