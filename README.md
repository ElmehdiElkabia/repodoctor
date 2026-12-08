# RepoDoctor

RepoDoctor diagnoses local setup problems in Python and Node.js repositories.
Run it after cloning a project to see which runtime, dependencies, environment
variables, ports, or Docker services need attention.

## Quick start

Use Python 3.11 or newer. Install from a RepoDoctor checkout, then scan the
directory containing the target project's manifests.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
repodoctor scan /path/to/project
repodoctor explain /path/to/project
repodoctor scan /path/to/project --json > report.json
```

On Windows, activate the environment with `.venv\Scripts\Activate.ps1` in
PowerShell. `python -m repodoctor` also runs the CLI. With no path, RepoDoctor
scans the current directory.

| Check | Inputs and behavior |
| --- | --- |
| Python runtime | Compares the active interpreter with `project.requires-python` and numeric `.python-version` pins. |
| Node.js runtime | Compares `node --version` with npm ranges in `package.json` engines, `.nvmrc`, and `.node-version`. Version manager aliases require a manual check. |
| Dependencies | Checks required Python distributions and their versions in the active environment. Checks direct npm dependencies and dev dependencies in the selected project's `node_modules`. |
| Environment | Compares variable names from `.env.example`, `.env.sample`, and `.env.template` against the shell environment and the project's `.env`. |
| Ports | Checks whether configured TCP ports can be bound locally. |
| Docker | Checks the Docker CLI and the default local daemon for projects with a Dockerfile, Compose file, or an explicit Docker setting. |
| Python source | Checks Python syntax with the active interpreter and reports malformed project manifests. |

The CLI exits with `0` for a report without errors, `1` when findings include
errors, and `2` for invalid usage or an inaccessible target.

### Configure ports and Docker

Add this to the target project's `pyproject.toml`:

```toml
[tool.repodoctor]
ports = [3000, 8000]
docker = true
```

For a standalone `repodoctor.toml`, put the same settings at the top level.
If both files define settings, RepoDoctor uses `repodoctor.toml`. Set
`docker = false` to skip the Docker probe when containers are optional.

## Local dashboard

Build the dashboard once from the RepoDoctor checkout using Node.js 22.13+ or 24+. The Python command then serves the exported dashboard and local API.

```sh
python -m pip install -e '.[dashboard]'
npm --prefix apps/dashboard ci --ignore-scripts
npm --prefix apps/dashboard run build
repodoctor dashboard /path/to/project
```

Open <http://127.0.0.1:8765/dashboard/> and choose **Run scan**. The dashboard
shows passed, failed, and warning checks, recommends next steps, and exports the
current report as JSON. The site also includes setup documentation and a
public landing page with a simulated terminal. Use `--port` to choose a different listener or `--assets` to
serve an export from a different build directory.

To run just the API, without a Node.js build:

```sh
repodoctor dashboard /path/to/project --api-only
curl -X POST http://127.0.0.1:8765/api/scan
```

The endpoint scans the directory chosen at startup and accepts an empty
request. It returns the same report shape as the CLI. The `checks` array
contains the outcome of each applicable check and indexes into `findings`.

## Development

```sh
python -m pip install -e '.[dev,dashboard]'
python -m pytest
ruff check .
ruff format --check repodoctor tests
mypy --strict repodoctor tests

npm --prefix apps/dashboard ci --ignore-scripts
npm --prefix apps/dashboard run lint
npm --prefix apps/dashboard run typecheck
npm --prefix apps/dashboard run build
```

The occupied-port integration test uses a loopback socket. GitHub Actions
checks Python 3.11 and 3.14 and builds the dashboard on Node.js 22.

## Scope

Scan each workspace root with its own manifest. The MVP checks direct
dependencies. Yarn Plug'n'Play installs, transitive graphs, Python optional
extras, direct URL provenance, and pip-specific options or requirement includes require manual
verification. Docker probes the default local socket or named pipe, and TCP
port findings reflect the state at scan time.

See the [architecture notes](docs/architecture.md) for the scan boundary and
module layout, the [roadmap](ROADMAP.md) for planned improvements, and the
[MIT license](LICENSE) for usage terms.

The [first-release audit](docs/architecture.md#first-release-audit) records the fixes, verification, and remaining trust boundaries.
