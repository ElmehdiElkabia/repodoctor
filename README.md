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
extras, and pip-specific options or requirement includes require manual
verification. Docker probes the default local socket or named pipe, and TCP
port findings reflect the state at scan time.

See the [architecture notes](docs/architecture.md) for the scan boundary and
module layout, the [roadmap](ROADMAP.md) for planned improvements, and the
[MIT license](LICENSE) for usage terms.

## Root Cause Explorer

Run `repodoctor explain .` or scan from the local dashboard to see ranked
hypotheses, the findings behind them, and recommended next steps. Select a
dashboard hypothesis to highlight its check and potentially affected checks in
the dependency graph. Both `repodoctor scan . --json` and
`repodoctor explain . --json` include `root_cause_analysis`, as do the API
response and dashboard export.

Declare prerequisites explicitly in `repodoctor.toml` at the repository root:

```toml
[services]
PostgreSQL = 5432
backend = 8000
frontend = 3000

[dependencies]
"service:backend" = ["service:PostgreSQL"]
"service:frontend" = ["service:backend"]
```

In `pyproject.toml`, use `[tool.repodoctor.services]` and
`[tool.repodoctor.dependencies]`. Each dependency table key is a dependent
check ID and its value is an array of prerequisite check IDs. Use
`service:<name>` for a configured service or one of `metadata`,
`python-runtime`, `python-dependencies`, `python-source`, `node-runtime`,
`node-dependencies`, `environment`, `ports`, and `docker`. Links appear when
both checks run. With no configured links, failures are evaluated independently.

Configure up to 16 services using integer ports from 1 to 65535. Names start
with an ASCII letter and may contain up to 40 ASCII letters, digits,
underscores, or hyphens in total. Each probe attempts a TCP connection to
`127.0.0.1` with a 250 ms timeout and sends no application data. A refusal
records a failed check. A timeout or other socket error records a warning.
Successful connections establish TCP reachability only.

If all three example probes are refused, the explorer ranks PostgreSQL first
because the declared links lead from its failed check to the failed backend
and frontend checks. Service identity, application health, and the reason for
each downstream refusal still require verification.

The analysis follows chains of failed checks and stops at passing, warning,
or absent checks. Independent failures remain candidates. A failed cycle
without another failed prerequisite retains its members as candidates because
their ordering is unknown. Failed candidates rank before warnings, with more
reachable failures ranked first and check IDs breaking ties. Each JSON
hypothesis includes the original check ID and observation, an explanation,
potentially affected check IDs, indexes into `findings`, and next steps.
All observations remain available in the original `checks` and `findings`.

## Smart Repair Mode

From the repository root, preview a repair plan before approving a change:

```sh
repodoctor fix --dry-run
repodoctor fix --interactive
repodoctor fix --history
repodoctor fix --rollback RUN_ID
```

You can also pass the repository path as an argument. Bare `repodoctor fix`
defaults to dry-run. The plan lists the finding, purpose, risk, prerequisites,
affected file, and exact command or manual action. Supported edits include a
line-numbered before-and-after preview. Interactive apply and rollback both
prompt with a default of No. RepoDoctor scans again after each execution
attempt and reports the resulting errors and warnings.

The executable allowlist covers two low-risk conversions in the active
RepoDoctor configuration file (`repodoctor.toml` or `[tool.repodoctor]` in
`pyproject.toml`):

| Verified finding | Supported edit |
| --- | --- |
| `invalid-ports` | Convert quoted decimal TCP ports in a single-line array to integers if the entire resulting array is valid. |
| `invalid-docker-setting` | Convert the quoted strings `"true"` and `"false"` to TOML booleans. |

RepoDoctor checks that each edit changes only the intended TOML values and
revalidates the finding and file after approval. Ambiguous formatting and
other findings receive manual guidance. Repair actions edit configuration
directly without invoking a shell. Software installation and process
termination are manual.

On POSIX systems, approved edits keep a byte-for-byte backup and an execution
record in a private, per-repository directory under
`${XDG_STATE_HOME:-$HOME/.local/state}/repodoctor`. Keep this directory private
because backups can contain configuration data. Rollback uses the run ID and
checks that the file still matches the repaired version before restoring it.
Windows supports plan review and manual guidance.

In the local dashboard, run a scan and select **Load repair plan**. The
read-only `POST /api/repairs` endpoint returns a fresh plan and execution
history for the repository selected at startup. Use **Refresh repairs**
after applying or rolling back in the CLI.
