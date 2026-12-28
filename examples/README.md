# Demo projects

These deliberately misconfigured projects can be scanned after installing
RepoDoctor. Start in the RepoDoctor checkout. The demos use empty variable
templates and leave the target projects’ dependencies uninstalled.

## Python onboarding

```sh
repodoctor explain examples/python-onboarding
```

| Finding code | Why it appears |
| --- | --- |
| `python-version` | The sample requires Python below 3.11, while RepoDoctor runs on Python 3.11 or newer. |
| `missing-python-dependency` | Flask is absent from a fresh RepoDoctor environment. |
| `missing-env` | `REPODOCTOR_DEMO_DATABASE_URL` is unset and the sample has no local dotenv assignment. |

Use a fresh virtual environment for the documented result. If Flask or the
named variable is already present, the matching finding will be absent.
The sample source is valid Python and the source check should pass.

## Node.js onboarding

Run the example with Node.js 22 or newer on `PATH`.

```sh
repodoctor explain examples/node-onboarding
```

| Finding code | Why it appears |
| --- | --- |
| `node-version` | The manifest requires Node.js 20. Without Node.js on `PATH`, the report shows `node-unavailable`. |
| `missing-node-dependency` | The sample has no installed Express dependency under `node_modules`. |
| `missing-env` | `REPODOCTOR_DEMO_API_URL` is unset and the sample has no local dotenv assignment. |

To demonstrate an occupied port, run the following in a second terminal
while port 45678 is available. The server listens on loopback and serves
only the Node demo directory.

```sh
python -m http.server 45678 --bind 127.0.0.1 --directory examples/node-onboarding
```

Rerun the scan and look for `port-occupied`. Stop the demo server with
Ctrl+C. If another service already owns that port, the check already reports
a conflict. For a JSON report, run `repodoctor scan examples/node-onboarding --json`.


## Dependency map

From the RepoDoctor checkout, build the dashboard using the
[dashboard instructions](../README.md#local-dashboard), then scan the demo.

```sh
repodoctor dashboard examples/dependency-map
```

Open [the local dashboard](http://127.0.0.1:8765/dashboard/), choose **Run scan**,
and select **Dependency map**. The example declares React, Next.js, and Flask
alongside Compose services for the web service, API, PostgreSQL, and Redis. The API's
`depends_on` entries and published port are verified declarations. The
PostgreSQL and Redis clients suggest separate inferred links. Missing demo
packages can produce failed framework environment checks. Compose services
stay unknown because discovery does not probe their running instances.

The map is reproducible from these files alone. Starting the Compose stack,
installing demo dependencies, setting secrets, or running Docker is optional
for discovery. A JSON-only example is
`repodoctor scan examples/dependency-map --json`.

### Supported declarations

- Direct dependencies in root `package.json`, `pyproject.toml`, and
  `requirements.txt` supply framework and client hints. Supported frontend
  identifiers include React, Next.js, Vue, Nuxt, Angular, Svelte, SvelteKit,
  and Astro. Backend identifiers include Express, Fastify, NestJS, Koa,
  Django, FastAPI, Flask, Starlette, and Litestar.
- The first root Compose file in this order supplies services and declared
  relationships — `compose.yaml`, `compose.yml`, `docker-compose.yaml`,
  `docker-compose.yml`. Discovery reads `depends_on`, a root build context,
  and numeric port mappings and exposures. It recognizes PostgreSQL, MySQL,
  MariaDB, MongoDB, Redis, Valkey, and Memcached image names.
- When a supported client matches exactly one declared service of that type,
  the map adds an inferred link. With no matching service, it shows a client
  hint. Multiple candidates are left unlinked. Inferred links do not verify
  runtime connectivity.
- RepoDoctor's configured TCP ports get individual health results. Published
  ports outside the configured checks, container ports, and UDP ports are
  shown without a health probe. Compose overrides, includes, YAML merges,
  profiles, variable interpolation, and port ranges are outside discovery
  scope. The map discloses when its size limits truncate the result.


## Root Cause Explorer

Use the dependency-map project to see how a confirmed port conflict can
affect several services in Compose startup order. In a separate terminal,
hold the demo's PostgreSQL host port open on loopback:

```sh
python -c 'import socket, time; s = socket.socket(); s.bind(("127.0.0.1", 15432)); s.listen(); time.sleep(3600)'
```

From the checkout with the dashboard built, run:

```sh
repodoctor dashboard examples/dependency-map
```

Open the dashboard, choose **Run scan**, then select **Root Cause Explorer**.
Choose **TCP port 15432 is occupied** and expand the potential impact on
`web`. The path runs from the occupied host port to `db`, then to `api`
and `web` through Compose dependencies. Select **Show affected components**
to highlight the same path. On the CLI the same evidence is available through
`repodoctor scan examples/dependency-map --json`.

The test observes the port conflict. The database, API, and web effects are
hypotheses based on startup configuration. A running database
might already own the port. Use Ctrl+C to stop the test listener.

## Plugins

[`plugins/codeowners`](plugins/codeowners/README.md) is an installable
example plugin. See [Plugins](../README.md#plugins) for the plugin API and
trust model.
