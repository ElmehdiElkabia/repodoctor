# Architecture

```text
repodoctor/
  checks/        Python, Node.js, environment, port, Docker, and security probes
  project.py     Repository metadata, configuration, and bounded file reads
  models.py      Typed findings and reports shared by every presentation
  diagnostics.py Runs applicable checks and plugins and builds the report
  compose.py     Bounded Compose parsing with string-only YAML loading
  graph.py, graph_models.py        Dependency map discovery
  root_causes.py, cause_models.py  Root Cause Explorer ranking
  repair_plans.py Verified repair rules and sanitized previews
  repairs.py     Approved file edits, backups, rollback, and history
  onboarding.py, onboarding_models.py  Ordered setup checklist and Markdown
  plugins.py     Public plugin API, opt-in loading, and output validation
  labs.py, lab_models.py  Opt-in experiments reported apart from findings
  npm_semver.py  Strict npm semver range matching for Labs
  health.py      Shareable health card data, SVG, and Markdown
  monitor.py     Polling file fingerprints, rescans, and finding changes
  pull_request.py Base report validation, comparison, and safe Markdown
  git_files.py   Git HEAD, reference, and worktree reads without running Git
  snapshots.py   Collect shareable environment observations
  snapshot_models.py  Versioned format and strict import validation
  snapshot_diff.py    Semantic comparison and relevance rules
  environment_history.py  SQLite checkpoints, deduplication, and retention
  history_analysis.py     Assessed health and checkpoint transitions
  local_state.py Private per-checkout state directory
  cli.py         Typer and Rich commands
  tui.py         Optional read-only Textual interface ([tui] extra)
  api.py         Loopback FastAPI endpoints and static dashboard serving
  mcp_server.py  Read-only MCP tools over stdio ([mcp] extra)
apps/dashboard/        Next.js static dashboard with Tailwind and shadcn/ui
apps/vscode-extension/ VS Code extension that runs the installed CLI
examples/      Broken demo projects and an example plugin package
tests/         Engine, CLI, API, MCP, terminal UI, and Git file tests
.github/       Continuous integration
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

Labs experiments run after the stable checks and plugins. Their results go
to a separate `labs` section that nothing built on findings reads: exit
codes, check statuses, root causes, onboarding, repairs, `pr`, health cards,
history, `watch`, the terminal UI, and the editor. `labs.run` also moves any
finding an experiment records through `Project` helpers out of the stable
list. The first experiment, lockfile sync, reproduces the `npm ci` rule with
`npm_semver.py`, a strict implementation of node-semver range matching that
was compared with node-semver 7.8.6 on more than a million range and version
pairs; `tests/test_npm_semver.py` keeps a recorded subset.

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
The `/demo/` page bundles saved reports of the example projects, generated
by `apps/dashboard/scripts/generate_demo_data.py` with the engine functions
the API uses, and renders them with the dashboard's components in a mode that
never scans or calls the API. That keeps a public host to static files:
nothing a visitor does reaches a RepoDoctor process. `REPODOCTOR_BASE_PATH`
sets a subpath for hosts such as GitHub Pages; the local dashboard always
uses the root.
Its tokens, components, and WCAG 2.2 AA rules are in
[design-system.md](design-system.md); `tests/accessibility.spec.ts` runs
axe-core on every page and dashboard view in CI.

## Local trust boundaries

- Projects are read as data. The engine skips symlinked source files and
  directories, reads bounded regular files, and ignores common generated
  directories. It compiles Python source in memory without executing it.
- RepoDoctor never runs `git`, because repository configuration can make Git
  commands execute programs. The security check parses the Git index as
  bounded data, and the Time Machine reads HEAD, references, packed-refs, and
  worktree metadata through `git_files.py`, accepting only well-formed
  reference names and refusing symlinked files. Index paths that are
  absolute, contain `..`, or pass through symlinked directories are rejected,
  and matched secret values are never stored.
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
- The terminal UI and `watch` run in the operator's terminal on the chosen
  directory. They poll file metadata only and render repository text as
  plain text. The terminal UI never changes files.
- The VS Code extension runs only in trusted workspaces. Its executable and
  timeout come from user settings, so a workspace cannot choose what runs.
  It runs the CLI without a shell, from the system temporary directory, with
  fixed arguments, a timeout, and an output limit, and keeps report paths
  inside the workspace folder.
- `repodoctor pr` treats the base report as untrusted input: it is limited to
  16 MiB and validated field by field, and finding text is escaped before it
  reaches pull request Markdown.
- Health cards are designed for publication. They contain aggregate counts
  and fixed check labels, never paths, names, values, messages, or plugin
  text.
- Reports include local paths, dependency names, and environment variable
  names. Results live in process memory or in report exports the operator
  chooses to write. The scanner and dashboard keep reports local.
  CI disables Next.js build telemetry with `NEXT_TELEMETRY_DISABLED=1`.

## Packaging and releases

The Python distribution is published as `repodoctor-local`; the import
package and the command are `repodoctor`. Release and CI builds copy the
static dashboard export into `repodoctor/_dashboard` before `python -m
build`, so a wheel serves the dashboard without Node.js. `repodoctor
dashboard` prefers a checkout's `apps/dashboard/out` when it has an
`index.html`, then the bundled copy, and `--assets` overrides both. The
bundled directory is ignored by Git.

`.github/workflows/release.yml` runs on `v*` tags. It refuses a tag that
does not match the version files, the changelog, and the release notes; runs
the tests; builds and smoke-tests the wheel; and publishes to PyPI with
Trusted Publishing, so no upload token is stored. Only the publish job gets
`id-token: write`, inside the `pypi` environment, which can require a
maintainer's approval; only the GitHub release job gets `contents: write`.
[docs/releasing.md](releasing.md) is the checklist.


## Full feature audit

Reviewed every presentation and trust boundary added since the first
release: Features 01–14, the CLI, terminal UI, API, dashboard, MCP server,
plugins, VS Code extension, packaging, CI, and documentation, on
December 28, 2026.

### Changes made

- Removed RepoDoctor's last Git invocation. The Time Machine ran
  `git rev-parse` in the scanned checkout to record the HEAD commit, and
  repository configuration can make some Git commands run programs. It now
  reads HEAD, loose and packed references, and linked-worktree metadata
  directly through the new `git_files.py`, shared with the security check's
  index reader. Tests compare the result with Git for loose, packed,
  detached, worktree, and SHA-256 repositories, and confirm that a
  `core.fsmonitor` program planted in a repository's config never runs.
- Documented the remaining API endpoints, dashboard `--port` and `--assets`
  options, `history --before`, and plugins in the checks table, and listed
  every module in this document.
- Added a changelog entry for Features 01–14 and pointed the security policy
  at this audit and the plugin trust model.

### Trust boundary review

| Area | Controls verified | Residual risk |
| --- | --- | --- |
| Engine and checks | Bounded reads, symlink refusal, in-memory compilation, string-only YAML, port probes that bind without listening | Results describe one machine at one time |
| Subprocess probes | Fixed tools outside the repository, fixed arguments, allowlisted environment, temporary working directory, 3-second timeout; no Git | Trusts the operator's `PATH` and Docker daemon |
| Loopback API | `127.0.0.1` only, Host allowlist against DNS rebinding, Origin and fetch-metadata checks on every endpoint, bodiless scans, one scan at a time, anti-framing headers | Any local process can call it |
| MCP server | Seven tools, all read-only and closed-world, no path inputs, bound to the startup directory | Names and paths reach the client's model |
| Plugins | Opt-in by name, never imported unless enabled, kill switch, validated and namespaced findings, error details withheld | Plugin code is unsandboxed and runs wherever a scan runs, including the API, MCP server, and editor |
| Labs | Opt-in by name; results confined to `Report.labs`, including findings an experiment records on the project; failures skipped without details; bounded, symlink-refusing reads; no declared specifiers in output | Experimental logic may be wrong; it cannot change stable results |
| Repairs | Two allowlisted TOML edits, explicit consent, private backups, atomic replacement, rollback; the dashboard, terminal UI, MCP server, and extension only preview | Manual actions remain the operator's responsibility |
| Snapshots and history | Allowlisted schema, strict import, name-only environment data, private SQLite state, bounded pages | Local state is protected only by file permissions |
| Health cards and `pr` | Aggregates with fixed labels; untrusted base reports validated; Markdown escaped | Bare URLs in finding text can still autolink on GitHub |
| Terminal UI and `watch` | Metadata-only polling, plain-text rendering, no file changes | None beyond the engine's |
| VS Code extension | Workspace trust, user-only executable setting, no shell, temporary working directory, timeout and output limits, path containment | Not yet exercised in a real VS Code instance |

### Verification performed

- Ran 215 Python tests, Ruff lint and formatting, and strict mypy on
  Python 3.13, and repeated the full suite and mypy on Python 3.11.18, the
  oldest supported version.
- Ran dashboard ESLint, TypeScript checking, the production build, and 10
  Playwright tests in Chromium.
- Ran 16 VS Code extension tests, including one against real CLI output, and
  packaged the extension with `@vscode/vsce`.
- Built the source distribution and wheel, passed `twine check --strict`,
  and scanned a demo project from a fresh wheel install.
- `pip-audit` on the installed Python environment and `npm audit` on both
  lockfiles reported no known vulnerabilities. A pattern search found no
  private keys or provider tokens in tracked files, and RepoDoctor's scan of
  its own repository reported no findings.
- Listed the MCP tools over the SDK client and confirmed their read-only
  annotations and inputs, and checked every CLI command and option against
  the README.

### Remaining risks

- Plugins run with the operator's permissions and are not sandboxed or
  timed out.
- Repositories using Git's reftable format record no commit in history.
- The VS Code extension is unpublished and untested inside VS Code itself.
- Windows and macOS remain outside the verification environment, including
  the extension's process handling and the port and executable probes.
- No versioned release has been published, so installs come from the
  repository.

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
