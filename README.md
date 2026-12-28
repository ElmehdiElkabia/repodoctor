# RepoDoctor

[![CI](https://github.com/ElmehdiElkabia/repodoctor/actions/workflows/ci.yml/badge.svg)](https://github.com/ElmehdiElkabia/repodoctor/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**Find out why a freshly cloned Python or Node.js project won’t run.** RepoDoctor
checks the active development environment and suggests a next step for each
finding. Run it in the terminal, export JSON for automation, or inspect the
same report in a local dashboard.

## Install

Use Python 3.11 or newer. Install the CLI from PyPI into a virtual
environment.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install repodoctor-local
```

The package is named `repodoctor-local` because PyPI treats `repodoctor` as
the same name as an unrelated project; the command is still `repodoctor`, and
`python -m repodoctor` also runs it. On Windows PowerShell, create the
environment with `py -3 -m venv .venv` and activate it with
`.venv\Scripts\Activate.ps1`, then run the same pip command.

Optional extras add the [dashboard](#local-dashboard), the
[terminal UI](#terminal-ui), and the [MCP server](#mcp-server):
`python -m pip install 'repodoctor-local[dashboard,tui,mcp]'`. The
[VS Code extension](#vs-code-extension) is attached to each
[GitHub release](https://github.com/ElmehdiElkabia/repodoctor/releases).

To work on RepoDoctor or try the example projects, install from a checkout
instead:

```sh
git clone https://github.com/ElmehdiElkabia/repodoctor.git
cd repodoctor
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

## Quick start

From the RepoDoctor checkout, try the intentionally broken Python demo. It
expects an older Python, declares a dependency absent from the fresh
environment, and asks for a variable that the demo leaves unset.

```sh
repodoctor explain examples/python-onboarding
repodoctor scan examples/python-onboarding --json > report.json
```

When the demo reports any error, the CLI exits with status `1`. Scan your own
project by passing its directory, or use `repodoctor scan .` from that project’s
root. The Python dependency check uses the interpreter that runs RepoDoctor,
so install or run it inside the environment you want to inspect.

| Exit code | Meaning |
| --- | --- |
| `0` | No error findings. Warnings can still be present. |
| `1` | The report contains at least one error. |
| `2` | Invalid usage or the target directory is inaccessible. |

The [demo projects](examples/README.md) include a Node.js runtime mismatch and a
recipe for producing an occupied port without installing the demo dependencies.

## What it checks

| Check | Inputs and behavior |
| --- | --- |
| Runtimes | Compares the active Python with `requires-python` or `.python-version`, and Node.js on `PATH` with ranges in `package.json`, `.nvmrc`, or `.node-version`. |
| Dependencies | Checks installed Python distribution names and versions, and the presence of direct Node.js dependencies and dev dependencies in local `node_modules`. |
| Environment | Compares names from `.env.example`, `.env.sample`, and `.env.template` with names available in the shell and local `.env`. Values stay out of reports. |
| Ports and Docker | Probes configured TCP ports and checks the default local Docker daemon when Docker is enabled or a Dockerfile or Compose file is present. |
| Python source | Checks syntax with the active interpreter without executing project source. |
| Security | Finds credential patterns in committed files, sensitive files tracked by Git, and Compose data stores published beyond loopback. See [Security Doctor](#security-doctor). |
| Plugins | Runs opt-in checks from installed packages that the project enables by name. See [Plugins](#plugins). |
| Labs | Runs opt-in experimental checks in a separate report section that never affects results or exit codes. See [RepoDoctor Labs](#repodoctor-labs). |

Configure TCP ports and Docker in the target project’s `pyproject.toml`.

```toml
[tool.repodoctor]
ports = [3000, 8000]
docker = true
```

Those fields can also appear at the top level of `repodoctor.toml`, which takes
precedence. Set `docker = false` if containers are optional. The security
check is on by default; see [Security Doctor](#security-doctor) for
`security` and `security_exclude`.

## Interactive demo

The static site includes `/demo/`, which shows every dashboard view and a
snapshot comparison for the three projects in `examples/`. Its reports are
real RepoDoctor output saved in `apps/dashboard/demo/samples.json`, bundled
into the page at build time. The demo runs no scans, calls no API, and works
on any static host. After changing a report shape or an example, regenerate
the samples. The script restarts itself with a minimal environment and
replaces absolute paths with repository paths:

```sh
python apps/dashboard/scripts/generate_demo_data.py
```

To publish the site on GitHub Pages, set **Settings → Pages → Source** to
**GitHub Actions**, then run the **Public demo** workflow from the Actions
tab. For another static host, build with `REPODOCTOR_BASE_PATH=/subpath`
when the site is not served from the domain root and upload
`apps/dashboard/out`.

## Local dashboard

The PyPI package includes the built dashboard, so install the extra and start
it:

```sh
python -m pip install 'repodoctor-local[dashboard]'
repodoctor dashboard /path/to/project
```

From a checkout, build the frontend first with Node.js 22.13 or later in the
22.x line, or Node.js 24 or newer. A checkout's own build is served in
preference to a bundled one.

```sh
python -m pip install -e '.[dashboard]'
npm --prefix apps/dashboard ci --ignore-scripts
npm --prefix apps/dashboard run build
repodoctor dashboard examples/python-onboarding
```

Open [127.0.0.1:8765/dashboard/](http://127.0.0.1:8765/dashboard/) and choose
**Run scan**. The dashboard shows check statuses, explanations, copyable
commands, and JSON export. The site root has a separate terminal demo with
simulated results. Live scans use the directory selected in the terminal.
The dashboard targets WCAG 2.2 AA: it works with a keyboard alone, announces
scan and comparison results to screen readers, and honors reduced motion. See
[docs/design-system.md](docs/design-system.md) for its colors, components,
and accessibility rules.

To use the API without building the frontend, start
`repodoctor dashboard /path/to/project --api-only` and send an empty
`POST /api/scan` to the same loopback address. The CLI and API share one report
shape. The `checks` array gives each check’s status and indexes into `findings`.
Use `--port` to pick another port from 1024 to 65535 (default 8765) and
`--assets` to serve an exported dashboard from another directory.

| Endpoint | Purpose |
| --- | --- |
| `POST /api/scan` | Scan the startup directory and return the report. |
| `POST /api/repairs` | Return the read-only repair plan and repair history. |
| `POST /api/health-card` | Return the health card data, SVGs, and Markdown. |
| `POST /api/snapshots/compare` | Compare two snapshot files sent as JSON strings. |
| `GET /api/history` | List environment checkpoints, with `?before=ID` for older pages. |
| `POST /api/history/capture` | Record an environment checkpoint. |
| `GET /api/history/compare` | Compare two checkpoints by `baseline` and `candidate` ID. |

Every endpoint accepts only local Host headers and rejects cross-origin
browser requests. Scan endpoints accept no parameters or request body and
run one at a time.

## Onboarding guide

Turn one scan into an ordered setup checklist for a fresh clone:

```sh
repodoctor onboard examples/python-onboarding
repodoctor onboard --json
repodoctor onboard --markdown > ONBOARDING.md
```

Steps run from runtimes through dependencies, configuration, services, and
verification. Each one gives the commands and source files it was derived
from and links to the findings that block it on this machine. **DONE** and
**TODO** come from the scan. **CHECK** means RepoDoctor cannot verify the
step, such as whether Compose services are running. Security and other
remaining findings are listed as follow-ups. RepoDoctor prints the commands
and never runs them.

| Step | Derived from |
| --- | --- |
| Runtimes | `requires-python`, `.python-version`, `engines.node`, `.nvmrc`, and `.node-version` |
| Python dependencies | `uv.lock`, `poetry.lock`, `pdm.lock`, `Pipfile.lock`, or `Pipfile`, otherwise a virtual environment with `requirements.txt`, `requirements-dev.txt`, `dev-requirements.txt`, and an editable install of the project |
| Node.js dependencies | `pnpm-lock.yaml`, `yarn.lock` (Yarn Berry with `.yarnrc.yml`), `bun.lock`, `package-lock.json`, or `npm install` without a lockfile; `corepack enable` for pnpm and Yarn when `packageManager` is declared |
| Configuration | Variable names from `.env.example`, `.env.sample`, and `.env.template`, and the configured TCP ports |
| Services | Docker and the services in the Compose file |
| Verification | The `dev`, `start`, `build`, `test`, and `lint` package scripts, up to three `[project.scripts]` entry points, pytest configuration or a declared pytest dependency, and a final `repodoctor scan .` |

Commands use POSIX shell syntax. `--markdown` prints a checklist without
statuses, findings, or local paths, so it can be committed. Like the rest of
the report, it names environment variables but never includes their values.
The same guide appears as `onboarding` in scan JSON and `POST /api/scan`, on
the dashboard's **Onboarding** tab, and through the MCP
`get_onboarding_guide` tool.

## Health cards

Publish setup health without exposing project details:

```sh
repodoctor card --format badge > docs/repodoctor-badge.svg
repodoctor card > docs/repodoctor-health.svg
repodoctor card --format markdown
repodoctor card --format json
```

The default format is the card SVG. A card summarizes one scan as the
overall status (healthy, warnings, or failing), error and warning counts, and
a status per check under RepoDoctor's own check titles. Plugin checks appear
together as **Plugin checks**, so plugin-supplied text stays out. Cards never
include paths, package or variable names, values, or finding messages. The
card and Markdown footer show the detected project kinds, the UTC scan date,
and the RepoDoctor version. Pass `--no-date` for output that changes only
when the results do, and `--label` to change the badge's left-hand text (up
to 24 characters). The command prints to standard output and exits with `0`;
use `repodoctor scan` to fail a CI job.

Reference a generated SVG from a README with
`![RepoDoctor setup health](docs/repodoctor-badge.svg)`. The dashboard's
**Health card** tab previews both SVGs, downloads them, and copies the
Markdown. The loopback API serves the same data at `POST /api/health-card`,
and the MCP server provides `get_health_card`. A card reflects the machine
that ran the scan.

## Interactive dependency map

Run `repodoctor dashboard examples/dependency-map`, open the local dashboard,
choose **Run scan**, then select **Dependency map**. Select a node or use the
component list to inspect related diagnostics and configuration evidence. Search
by name, technology, or source, and filter by type, health, or relationship
confidence. Use the canvas controls to zoom and fit the map.

A **verified** relationship has an explicit declaration in the scanned files.
An **inferred** relationship comes from a recognized client dependency and is
shown with a dashed line. Port and Docker health come from their existing
diagnostics. Framework health reflects the associated language checks.
Services and ports without an applicable check appear as **Unknown**.

The map is also included in CLI JSON and `POST /api/scan` as `dependency_map`.
See the [demo and discovery scope](examples/README.md#dependency-map) for
supported inputs and limitations.

## Root Cause Explorer

After a dashboard scan, open **Root Cause Explorer** to see ranked hypotheses,
the findings behind them, and recommended next steps. Use **Show affected
components** to highlight the hypothesis origin and possible downstream paths
on the dependency map. The report separates confirmed scan failures from
warnings and potential effects.

The engine ranks observed failures before warnings, then orders failures by
the number of components reached through declared paths and the total potential
reach. The original finding order breaks ties. Declared paths are preferred
when an inferred path reaches the same component.

The CLI and API JSON include `root_causes.hypotheses`, with references into
`findings` and `dependency_map`. See the
[local port-conflict demo](examples/README.md#root-cause-explorer) for a
reproducible cascade. Service availability and request failures require
separate evidence. A graph path describes what could be affected at startup.

## Security Doctor

Every scan includes a **Security** check. It reads files as data, never runs
`git` or project code, and reports the rule, file, and line without the
matched value.

| Finding | Severity | Detection |
| --- | --- | --- |
| `exposed-secret` | Error | A high-confidence credential format: private key blocks and AWS, GitHub, GitLab, Slack, Stripe live, Google API, npm, PyPI, Anthropic, and OpenAI keys. Obvious placeholders and documentation examples are skipped. |
| `tracked-secret-file` | Error | A local `.env` file (templates excluded), SSH private key, `.netrc`, `.git-credentials`, `.pgpass`, AWS credentials file, or `.p12`, `.pfx`, `.jks`, or `.keystore` file tracked by Git. |
| `exposed-data-service` | Warning | A Compose PostgreSQL, MySQL, MariaDB, MongoDB, Redis, Valkey, or Memcached service that publishes a port without a loopback host address. |

In a Git checkout, RepoDoctor reads the Git index directly and scans tracked
and staged files as they exist in the working tree, so untracked and ignored
files such as a local `.env` stay out of scope. It supports index versions
2 to 4 with SHA-1 or SHA-256 object names. For a split or sparse index, a
`.git` file it cannot follow, or a corrupt index, it reports
`git-index-unverified` and scans the working tree instead. Outside Git it
scans the working tree, skipping hidden and generated directories, symlinks,
and local `.env` files. Binary files and files over 2 MiB are skipped. A scan
covers at most 50,000 files, 64 MiB, and 100 findings, then reports
`security-scan-limited`.

Exclude test fixtures or vendored files with glob patterns relative to the
scanned root. A `*` also matches `/`, and a trailing `/` excludes a
directory. Set `security = false` to turn the check off.

```toml
[tool.repodoctor]
security_exclude = ["tests/fixtures/", "docs/*.md"]
```

Treat a reported credential as compromised: rotate it with the provider,
remove it from the file, and load it from the environment or a secret
manager. Removing a value from the latest commit leaves it in Git history.
Security findings appear in Smart Repair as manual actions. The Root Cause
Explorer leaves them out, because they do not explain a startup failure.
Dependency vulnerability advisories need an advisory database and are
outside this offline check.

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

In the local dashboard, run a scan, open **Smart Repair**, and select
**Load repair plan**. The
read-only `POST /api/repairs` endpoint returns a fresh plan and execution
history for the repository selected at startup. Use **Refresh repairs**
after applying or rolling back in the CLI.

## Works on My Machine Mode

From the same project revision on both machines, export snapshots and compare
them. Use the working machine as the baseline when available.

```sh
repodoctor snapshot --output environment-a.json
repodoctor snapshot --output environment-b.json
repodoctor diff environment-a.json environment-b.json
```

Pass a project directory to `snapshot` to scan it instead of the current
directory. The output path must be new. Use `diff --json` for structured
results, including matching observations. In the local dashboard, open
**Compare** and choose the two JSON files for a side-by-side view. The
loopback API validates both files and compares them in memory without
probing either machine.

Schema version 1 includes the normalized operating system and architecture,
applicable Python and Node.js runtime versions, direct dependency versions
and availability, Docker daemon availability where applicable, explicitly
configured TCP port bind status, and required environment variable names
and presence. Python dependency markers are evaluated for the machine
creating the snapshot. Node.js dependency versions come from package manifests
within the scanned checkout, with unverified entries marked unknown.

For Compose services, the snapshot checks up to 16 distinct eligible
published TCP ports on IPv4 loopback. A listener shows endpoint reachability
only. The snapshot cannot establish which process owns the listener or
whether the application is healthy. Internal, UDP, and non-loopback-only
service endpoints are unverified.

Snapshots contain environment variable names and presence only. They omit
environment values, paths, hostnames, manifest contents, and version build
or local identifiers. Names can still reveal project details and merit review
before sharing. The importer requires UTF-8 JSON, a supported schema version,
unique keys, known fields and values, and a maximum size of 512 KiB per file.

The comparison highlights a potential blocker when a resource is available
on one machine and blocked on the other. It flags version drift, one-sided
observations, and uncertain checks for review. OS and architecture differences
are context. For example, a missing database variable can explain a startup
failure, while an OS difference alone calls for no repair.

## Environment Time Machine

Record a snapshot while the project works and again after a change or
failure. Use the timeline or compare retained checkpoints:

```sh
repodoctor snapshot
repodoctor history
repodoctor diff --previous
repodoctor diff --from 1 --to 4
```

The **History** page in the local dashboard can record a checkpoint, page
through older entries, and compare any pair. `diff --previous` compares the
two most recent retained checkpoints. The existing `snapshot --output
environment.json` command writes a portable file without adding a history
entry. Pass a checkout path to `history` and `snapshot`, or `--path` to a
history-backed `diff`, to work with another checkout.

The SQLite database lives under `${XDG_STATE_HOME:-$HOME/.local/state}/repodoctor`,
scoped to the resolved checkout path. Checkpoints record UTC capture and
last-observed times and the Git HEAD commit, which RepoDoctor reads from
Git's files without running Git. Loose and packed references, detached HEAD,
and linked worktrees are supported; repositories using the reftable format
record no commit. The Git commit describes HEAD and does not identify
uncommitted edits. Repeating the
same snapshot at the same commit updates the most recent checkpoint.
Nonconsecutive repeats keep their place in the timeline and share the
stored snapshot payload.

The timeline classifies runtime, direct dependency, service, and configuration
drift. Configuration uses the observed required-variable names and presence
and the configured TCP port checks. Health describes recorded observations.
Missing or incompatible prerequisites, occupied configured ports, and an
unavailable Docker daemon indicate a failed checkpoint. A Compose TCP refusal
is a failed endpoint observation, and service identity and application health
still need verification. Insufficient or inconclusive probes yield an
unverified checkpoint. Comparisons highlight a
healthy-to-failed transition and explain relevant differences. Timing alone
cannot establish the cause.

History keeps the most recent 100 checkpoints by default. Set a per-checkout
limit between 1 and 1,000, list checkpoints older than an ID with `--before`,
remove a checkpoint or clear the timeline, and export a sanitized copy:

```sh
repodoctor history --before 40
repodoctor history --keep 50
repodoctor history --delete 12
repodoctor history --clear
repodoctor history --export environment-history.json
```

Retention changes and deletions prompt before pruning unless `--yes` is
supplied. Deleting history removes associated stored payloads once no
checkpoint references them. Exports contain versioned snapshots and checkpoint
metadata, with environment variable names and presence only. Captures happen
on demand, or on each result change with `repodoctor watch --record`, and
the timeline is for investigation.

## Terminal UI

Browse a report interactively without leaving the terminal. Install the
optional extra, then start the UI:

```sh
python -m pip install 'repodoctor-local[tui]'
repodoctor tui
repodoctor tui path/to/project --interval 5
```

The **Findings** tab lists every check with its status and finding count.
Choose a check to filter its findings, and choose a finding to see its
location and how to fix it. **Onboarding** shows the ordered setup checklist,
and **Repairs** previews the repair plan with exact file changes. Identical
repairs for several findings appear once with a count.

| Key | Action |
| --- | --- |
| Arrow keys, Tab | Move between checks and findings |
| `1`, `2`, `3` | Show Findings, Onboarding, or Repairs |
| `r` | Rescan now |
| `w` | Turn file watching on or off |
| `q` | Quit |

The summary line shows error and warning counts, the scan time, and how many
findings are new or resolved since the previous scan. Watching uses the same
metadata polling as `repodoctor watch`, every two seconds unless `--interval`
says otherwise. The UI never changes files: apply allowlisted repairs with
`repodoctor fix --interactive`, which asks first. Without the extra,
`repodoctor tui` explains how to install it and exits with `2`.

## Live monitoring

Keep RepoDoctor running while you work and see setup problems as they appear:

```sh
repodoctor watch
repodoctor watch --record
repodoctor watch --json --rescan 300
```

`watch` scans once, then checks file names, sizes, and modification times
every two seconds without reading file contents. When files change, it waits
until they stop changing, rescans, and prints only new and resolved
findings. A new error is marked as a regression, and clearing the last error
is marked as **NO ERRORS**. Runtimes, services, ports, and environment
variables change outside the repository, so `watch` also rescans every 60
seconds. Set `--rescan` to change that or to `0` to turn it off.

| Option | Effect |
| --- | --- |
| `--interval SECONDS` | Time between file checks, from 0.5 to 3600 seconds (default 2). |
| `--rescan SECONDS` | Time between rescans without file changes; `0` or at least the interval (default 60). |
| `--record` | Record an Environment Time Machine checkpoint at the start and each time the findings change. |
| `--count N` | Stop after N scans, including the first. |
| `--json` | Print one JSON event per line with counts, `regression`, `added` and `resolved` findings, and the checkpoint. |

Checkpoints hold the environment snapshot, not source findings, so a
source-only change such as a syntax error reports that the environment is
unchanged since the existing checkpoint. File watching skips hidden and
dependency directories and symbolic links and covers the first 50,000
entries; interval rescans still cover the whole repository. Press Ctrl+C to
stop. With `--count`, the exit status follows the last scan like
`repodoctor scan`.

## Pull Request Doctor

See which setup problems a branch introduces or resolves. Save a scan of the
base branch, then compare the branch with it:

```sh
repodoctor scan --json > repodoctor-base.json
repodoctor pr --base repodoctor-base.json
repodoctor pr --base repodoctor-base.json --markdown > comment.md
repodoctor pr --base repodoctor-base.json --json
```

Run the base scan on the base branch, for example in a separate checkout, and
on the same machine as the branch scan. `repodoctor scan` exits with `1` when
the base has errors, which still produces a usable report. Findings match by
severity, code, path, and message, so moving a finding to another line does
not count as a change. The comparison also lists checks whose status changed.

`--markdown` prints a pull request comment with introduced and resolved
findings and check changes. Untrusted text such as file names is escaped, so
it cannot add HTML, links, headings, or mentions to the comment, and each
section lists up to 50 findings. `pr` exits with `1` when the branch
introduces an error. Use `--fail-on warning` to fail on any introduced
finding, or `--fail-on never` to only report. Invalid or oversized (over
16 MiB) base reports exit with `2`.

In GitHub Actions, check out both branches and add the comment to the job
summary:

```yaml
- uses: actions/checkout@v4
  with:
    ref: ${{ github.base_ref }}
    path: base
- uses: actions/checkout@v4
  with:
    path: head
- uses: actions/setup-python@v5
  with:
    python-version: "3.12"
- run: python -m pip install 'repodoctor-local==0.2.*'
- run: repodoctor scan base --json > base.json || test $? -eq 1
- run: repodoctor pr head --base base.json --markdown >> "$GITHUB_STEP_SUMMARY"
```

Comparing saved reports means RepoDoctor never runs Git or reads another
branch itself.

## MCP server

Give AI coding agents the same diagnostics over the
[Model Context Protocol](https://modelcontextprotocol.io). Install the
optional extra in the environment you want to diagnose, because the Python
dependency check uses the interpreter that runs RepoDoctor.

```sh
python -m pip install 'repodoctor-local[mcp]'
repodoctor mcp /path/to/project
```

The server speaks MCP over stdio and is meant to be launched by an MCP
client. For Claude Code, run
`claude mcp add repodoctor -- /path/to/.venv/bin/repodoctor mcp /path/to/project`.
Clients that use a JSON configuration accept the same command:

```json
{
  "mcpServers": {
    "repodoctor": {
      "command": "/path/to/.venv/bin/repodoctor",
      "args": ["mcp", "/path/to/project"]
    }
  }
}
```

| Tool | Result |
| --- | --- |
| `scan_repository` | The `repodoctor scan --json` report, including findings, recommended actions, the dependency map, root causes, and the onboarding guide. |
| `get_onboarding_guide` | The onboarding checklist with linked findings and a shareable Markdown version. |
| `get_health_card` | The health card data with Markdown, card SVG, and badge SVG. |
| `plan_repairs` | A fresh Smart Repair plan with change previews and repair history, matching `POST /api/repairs`. |
| `list_checkpoints` | The environment timeline, newest first. Pass `before` to page. |
| `compare_checkpoints` | A comparison of two checkpoint IDs, or of the two most recent checkpoints when both are omitted. |
| `compare_snapshots` | A comparison of two snapshot file contents from `repodoctor snapshot --output`, up to 512 KiB each. |

Every tool is read-only and works on the directory given at startup. Tools
take no path arguments, run one scan at a time, and never apply repairs,
record checkpoints, install software, or execute project code. Apply
repairs and record checkpoints with the CLI. Reports include local paths,
dependency names, and environment variable names, never their values, and
the MCP client passes them to its model. Some clients start servers with a
reduced environment; set `XDG_STATE_HOME` in the client's server
configuration if you use a custom state directory for history and repairs.

## VS Code extension

`apps/vscode-extension` shows RepoDoctor findings in the VS Code Problems
panel. It runs the RepoDoctor CLI you have installed, so results match
`repodoctor scan`. Folders are scanned at startup and one second after a
save, and the status bar shows the error and warning count. Commands open the
onboarding guide as Markdown and preview the repair plan; repairs are still
applied with `repodoctor fix --interactive`.

Scans run only in trusted workspaces, and a workspace's own settings cannot
change the executable. The extension is not on the Marketplace yet. Download
the `.vsix` package from a
[GitHub release](https://github.com/ElmehdiElkabia/repodoctor/releases), or
build one, and install it with **Extensions: Install from VSIX…**:

```sh
cd apps/vscode-extension
npm ci --ignore-scripts
npm run compile
npx @vscode/vsce package
```

See the [extension README](apps/vscode-extension/README.md) for settings and
the security model.

## Plugins

Add organization-specific checks with installed Python packages. A plugin
registers a `repodoctor.plugins.Plugin` under the `repodoctor.checks` entry
point group, and a project enables it by name:

```toml
[tool.repodoctor]
plugins = ["codeowners"]

[tool.repodoctor.plugin_settings.codeowners]
severity = "error"
```

```sh
python -m pip install ./examples/plugins/codeowners
repodoctor plugins
repodoctor scan .
```

A plugin's `check` function receives a read-only `CheckContext` with the
repository root, detected project kinds, its settings table, and
`read_text()`, which reads UTF-8 files under 2 MiB inside the repository
without following symlinks. It yields `Finding` objects. Each enabled plugin
becomes its own check. RepoDoctor prefixes finding codes with the plugin name,
such as `codeowners:missing-codeowners`, so they never collide with built-in
codes. Findings appear everywhere the report does, including Smart Repair,
onboarding, the API, the dashboard, and the MCP server. The
[example plugin](examples/plugins/codeowners/README.md) is a complete
package to copy.

Plugins run inside the RepoDoctor process with your permissions, so treat
them like any other package in that environment:

- A project can enable only plugins already installed in the environment that
  runs RepoDoctor. Plugins it does not name are never imported, and
  `repodoctor plugins` lists installed plugins without importing them.
- Set `REPODOCTOR_NO_PLUGINS=1` to turn off every plugin on a machine.
- A plugin that fails to import, targets another plugin API version, raises
  an error, or returns invalid findings produces a warning instead of ending
  the scan. Each plugin can report up to 100 findings. Error details stay
  out of the report.
- RepoDoctor validates finding codes, messages, and relative paths, but it
  cannot sandbox plugin code or stop a plugin that hangs.

| Finding | Meaning |
| --- | --- |
| `plugin-missing`, `plugin-ambiguous` | The named plugin is not installed, or more than one package provides it. |
| `plugin-invalid` | The plugin could not be imported or does not provide a supported `Plugin`. |
| `plugin-failed`, `plugin-invalid-finding`, `plugin-findings-limited` | The plugin raised an error, returned unusable findings, or exceeded the limit. |
| `plugins-disabled` | `REPODOCTOR_NO_PLUGINS` is set. |
| `invalid-plugins-setting` | `plugins` or `plugin_settings` has the wrong shape. |

## RepoDoctor Labs

Labs holds experimental checks that are useful before they are ready to be
stable. Each experiment is off until a project names it:

```toml
[tool.repodoctor]
labs = ["lockfile-sync"]
```

`labs` can also appear at the top level of `repodoctor.toml`. Run
`repodoctor labs` (or `repodoctor labs --json`) to list the experiments and
see which ones a project enables.

Experiments follow fixed rules:

- Results appear in their own **Labs** section of the terminal output, the
  dashboard, and the JSON report (`labs`). They are never added to
  `findings` or `checks`, so they cannot change exit codes, check statuses,
  `repodoctor pr`, health cards, history, `watch`, or editor diagnostics.
- Experiment finding codes may change or disappear between releases.
- Experiments read files with the same limits as stable checks and never run
  project code or package managers.
- An unknown name or a malformed `labs` setting appears as a notice in the
  Labs section, never as a finding. An experiment that fails is shown as
  skipped, without error details.

An experiment graduates by moving into the stable checks with documented
codes. The terminal UI and the VS Code extension show stable results only.

### Lockfile sync

`lockfile-sync` compares `package.json` with `npm-shrinkwrap.json` or
`package-lock.json` (lockfile versions 2 and 3, from npm 7 and newer) the way
`npm ci` does: every dependency in `dependencies`, `devDependencies`,
`optionalDependencies`, and non-optional `peerDependencies` needs a top-level
lockfile entry whose version satisfies the declared range. Ranges are matched
with npm's semver rules, checked against node-semver. Dist-tags, aliases,
links, and Git or file sources are counted as not compared. Messages name
packages and locked versions only, never declared specifiers, which can
contain URLs with credentials.

| Code | Severity | Meaning |
| --- | --- | --- |
| `not-in-lockfile` | Error | A declared dependency has no lockfile entry, so `npm ci` refuses to install. |
| `version-not-satisfied` | Error | The locked version is outside the declared range, so `npm ci` refuses to install. |
| `stale-lockfile-entry` | Warning | The lockfile still lists a dependency that `package.json` no longer declares. |
| `multiple-lockfiles` | Warning | Lockfiles for more than one package manager are committed. |
| `unreadable-lockfile` | Warning | The lockfile is not a regular JSON file under 64 MiB, for example after a merge conflict. |

Projects with only `yarn.lock`, `pnpm-lock.yaml`, or a Bun lockfile, with no
lockfile, or with lockfile version 1 are skipped with a note.

## Architecture

```mermaid
flowchart LR
    terminal["Terminal and JSON CLI"] --> engine["Shared diagnostic engine"]
    agent["MCP client"] -->|"stdio"| mcp["Read-only MCP server"]
    mcp --> engine
    browser["Local dashboard in browser"] -->|"POST /api/scan"| api["FastAPI on 127.0.0.1"]
    api --> engine
    engine --> files["Static manifests, source and env names"]
    engine --> probes["Local runtimes, packages, ports and Docker"]
    engine --> report["Typed report and recommendations"]
```

The Typer/Rich CLI, the FastAPI dashboard, and the stdio MCP server share
the same Python checks.
The Next.js dashboard builds to static files served by FastAPI on the same
origin. See the [architecture and release audit](docs/architecture.md) for the
module layout and trust boundaries.

## Scope and contributing

Scan one workspace root at a time. Transitive dependencies, Yarn
Plug’n’Play, Python optional extras, direct URL provenance, and installer
directives such as pip requirement includes need manual verification.
Docker probing targets the default local endpoint. JSON exports can include
local paths and package or environment variable names.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) ·
[Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md) · [MIT license](LICENSE)
