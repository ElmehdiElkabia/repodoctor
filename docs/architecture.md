# Architecture

```text
repodoctor/
  checks/       Python, Node.js, environment, port, Docker, and security probes
  project.py    Repository metadata and diagnostic configuration
  models.py     Typed findings and reports shared by CLI and API
  diagnostics.py
  repair_plans.py Verified repair rules and sanitized previews
  onboarding.py  Ordered setup checklist and Markdown export
  plugins.py     Public plugin API, opt-in loading, and output validation
  health.py      Shareable health card data, SVG, and Markdown
  monitor.py     Polling file fingerprints, rescans, and finding changes
  pull_request.py Base report validation, comparison, and safe Markdown
  tui.py         Optional read-only Textual interface ([tui] extra)
  onboarding_models.py  Guide steps shared by every presentation
  repairs.py     Approved file edits, backups, rollback, and history
  snapshots.py   Collect shareable environment observations
  snapshot_models.py  Versioned format and strict import validation
  snapshot_diff.py    Semantic comparison and relevance rules
  environment_history.py  SQLite checkpoints, deduplication, and retention
  history_analysis.py     Assessed health and checkpoint transitions
  cli.py
  api.py
  mcp_server.py  Read-only MCP tools over stdio
apps/dashboard/ Next.js static dashboard with Tailwind and shadcn/ui components
tests/          Engine, CLI, and API tests
.github/        Continuous integration
```

The engine loads one directory's manifests, invokes relevant checks, and
returns a typed report. Each finding has a stable code, severity, location,
and recommended action. Typer and Rich render the report at the terminal.
FastAPI returns the same data for the dashboard. Consumers can key on the
finding code when displaying or grouping results. `checks` records the status
of each applicable check and indexes into the existing `findings` array.

The onboarding guide is built after the other checks from the same project
metadata, check results, and Compose declarations. Step details and commands
come from repository files and fixed templates; statuses and finding links
come from the scan. Script and entry point names are validated before they
appear in a command, and the guide never runs commands.

Live monitoring polls file metadata, never contents, under the same
directory, symlink, and entry limits as the scanners, and rescans with the
normal diagnostic engine. With `--record` it saves checkpoints through the
existing history module, which keeps retention and deduplication.

Pull Request Doctor compares a scan with a saved base report rather than
reading Git. The base file is untrusted: it is size-limited and validated,
and finding text is escaped before it reaches pull request Markdown.

The terminal UI is a presentation layer like the CLI. It runs scans and
file polling in worker threads, renders repository text as plain text rather
than markup, and only previews repairs; applying them stays in
`repodoctor fix`.

The VS Code extension in `apps/vscode-extension` is another presentation
of `repodoctor scan --json`. It runs the installed CLI without a shell, from
the system temporary directory, with a timeout and output limit, and only in
trusted workspaces. The executable comes from user settings only. It
validates the report and keeps finding paths inside the workspace folder
before creating diagnostics.

Health cards reduce a report to aggregate results with fixed check labels,
then render SVG and Markdown from that data with escaped text. The CLI, API,
MCP server, and dashboard share the renderers; the dashboard shows the SVGs
as images.

Repair planning uses current diagnostic findings and orders manual actions
using the root-cause report. The CLI handles consent. The executor validates
the approved snapshot against a fresh scan, journals the backup before an
atomic file replacement, and records the follow-up scan outcome. The local
API exposes read-only previews and execution summaries. Backup contents stay
in private local state.

Snapshot capture reuses local runtime, manifest, environment, and port
checks. It exports an allowlisted observation schema without serializing
diagnostic reports or project data. CLI and dashboard comparisons share a
pure engine over validated snapshots. The local comparison endpoint accepts
bounded JSON and has no dependency on the configured checkout.

Environment history shares the private checkout-scoped state directory with
Smart Repair and stores its records in a separate SQLite database. Database
migrations and writes run in transactions. Checkpoints reference canonical
snapshot payloads by digest, preserving commit and observation metadata
without duplicating content. Timeline and export reads use bounded pages or
streamed rows. The localhost API can capture and compare checkpoints, while
retention and deletion are CLI operations.

The MCP server wraps the same engine functions as the API in read-only
tools. It uses the official MCP Python SDK, an optional dependency, and the
stdio transport, so only the process that launched it can send requests.
Repair overviews come from one helper shared with the API.

The dashboard is a Next.js static export served by FastAPI. The browser uses
the same origin for assets and API requests. Node.js is needed to build the
dashboard, and the Python process serves the finished assets. The CLI is
available with a smaller base install and the API dependencies are optional.
The landing page and docs can be served as static files on a public host. The
dashboard requests a scan only from a localhost origin after a user action.
[Next.js static export documentation](https://nextjs.org/docs/app/guides/static-exports)

## Local trust boundaries

- Projects are read as data. The engine skips symlinked source files and
  directories, reads bounded regular files, and ignores common generated
  directories. It compiles Python source in memory without executing it.
- The security check parses the Git index as bounded data instead of running
  `git`, because repository configuration can make Git commands execute
  programs. It rejects index paths that are absolute, contain `..`, or pass
  through symlinked directories, and never stores matched values.
- Plugins are installed packages that run in the RepoDoctor process. Project
  configuration selects plugins by entry point name but cannot install or
  locate code. Unnamed plugins are never imported, `REPODOCTOR_NO_PLUGINS`
  disables them all, and plugin output is validated, namespaced, and capped.
  Plugin code itself is trusted like the interpreter.
- Runtime and Docker probes use fixed arguments, a three-second timeout, an
  isolated working directory, and an environment allowlist. The executable
  lookup trusts the operator's absolute PATH entries outside the selected
  repository. Docker uses the default local endpoint. Report messages omit
  raw manifest parse failures and command output.
- Environment diagnostics use names from template files and look for matching
  names in the current environment or `.env`. They discard the file values
  and report missing names only. Repair steps describe actions for the
  operator to take.
- The API binds to IPv4 loopback, accepts local Host headers, rejects
  cross-origin browser scans, and runs one scan at a time for the startup
  directory. API clients cannot choose arbitrary paths or submit scan
  settings. Use dashboard assets from a trusted RepoDoctor build.
- The MCP server is bound to the directory given at startup, offers no path
  arguments or write operations, and serializes scans with a lock. Its tools
  return the same sanitized reports without environment values, but names
  and paths reach the client's model.
- Reports include local paths, dependency names, and environment variable
  names. Results live in process memory or in report exports the operator
  chooses to write. The scanner and dashboard keep reports local.
  CI disables Next.js build telemetry with `NEXT_TELEMETRY_DISABLED=1`.


## First-release audit

Reviewed the diagnostic engine, CLI, API and static serving, dashboard,
dependency declarations, packaging, CI, documentation, and tests on
December 8, 2026.

### Changes made

- Raised the dashboard's minimum Starlette version above the affected
  Windows static-file releases. The localhost dashboard sends anti-framing
  headers. Missing scan roots get a 404, and the API uses the same report
  serializer as the CLI, including for non-UTF-8 filenames.
  [GitHub advisory GHSA-wqp7-x3pw-xc5r](https://github.com/advisories/GHSA-wqp7-x3pw-xc5r)
- Corrected diagnostic results for malformed dotenv entries, bare names in
  local dotenv files, unreadable dotenv files, and unavailable TCP address
  families. Rejected duplicate keys and nonstandard constants in Node.js
  manifests. Python checks follow the active interpreter's site-path order
  and report installed direct-URL dependencies as unverified when only
  membership can be checked.
- Bounded Python source enumeration to 50,000 filesystem entries and
  compilation to 64 MiB of source. Limits yield a partial-scan warning.
  Custom virtual environments with a `pyvenv.cfg` marker are skipped.
  Node.js requirements are parsed once. Trusted tool lookup preserves the
  executable name for version manager shims.
- Validated dashboard reports before rendering, including finding indexes.
  A malformed response keeps the last valid report visible. The browser
  stops waiting after 30 seconds and rejects scan redirects.

### Verification performed

- Ran all Python tests, Ruff lint and formatting, and strict mypy.
  Regression coverage includes dotenv decisions and redaction, port probe
  failures, strict JSON, scan limits, interpreter metadata, executable
  resolution, anti-framing headers, and API/CLI report parity. A read-only
  version probe also passed against the local Linux Docker daemon.
- Ran ESLint, TypeScript checking, and the production Next.js static build.
  Chromium exercised the public sample and docs, real localhost scans,
  filters, clipboard, export, rescans, mobile layout, and handling of an
  incompatible report.
- Built the Python source distribution and wheel with `uv build` and
  installed the wheel with the dashboard extra in a fresh environment.
  Verified the installed command and inspected the wheel's contents.
- Ran `npm audit` for the dashboard lockfile and `pip-audit` for the installed
  Python environment. The services reported no known advisories for those
  versions at audit time. The editable RepoDoctor package was excluded from
  the dependency scan. A targeted private-key and token pattern search found
  no matches in tracked files.

### Remaining limits

- Scans assume a stable checkout and a trusted interpreter, PATH and dashboard
  build. The local API relies on the permissions and filesystem of a trusted
  single-user machine.
- A server-side scan can continue after the browser times out. Scope scans
  to the relevant project directory. Reports still include local paths,
  package names, and missing variable names.
- Direct dependencies and one workspace root are checked at a time. Package
  provenance, dependency graphs, some installer-specific formats, and custom
  Docker endpoints require manual verification. TCP availability is a
  point-in-time result.
- Browser, socket, and Docker verification ran on Linux. Native Windows and
  macOS runs were outside the verification environment. The wheel contains the
  CLI and API. Build the dashboard assets separately from the repository.
