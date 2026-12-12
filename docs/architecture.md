# Architecture

```text
repodoctor/
  checks/       Python, Node.js, environment, port, and Docker probes
  project.py    Repository metadata and diagnostic configuration
  models.py     Typed findings and reports shared by CLI and API
  diagnostics.py
  root_causes.py  Rule-based analysis of checks and declared prerequisites
  repair_plans.py Verified repair rules and sanitized previews
  repairs.py     Approved file edits, backups, rollback, and history
  cli.py
  api.py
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

The root-cause analyzer consumes check statuses, finding indexes, and configured
prerequisite links. Iterative traversal follows observed failures and tracks
visited nodes so cycles terminate. The analyzer shares its ranked hypotheses and
dependency links with the CLI and dashboard through the report model.

Repair planning uses current diagnostic findings and orders manual actions
using the root-cause report. The CLI handles consent. The executor validates
the approved snapshot against a fresh scan, journals the backup before an
atomic file replacement, and records the follow-up scan outcome. The local
API exposes read-only previews and execution summaries. Backup contents stay
in private local state.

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
- Runtime and Docker probes use fixed arguments, a three-second timeout, an
  isolated working directory, and an environment allowlist. The executable
  lookup trusts the operator's absolute PATH entries outside the selected
  repository. Docker uses the default local endpoint. Report messages omit
  raw manifest parse failures and command output.
- Configured service probes connect only to IPv4 loopback using bounded timeouts
  and send no application data.
- Environment diagnostics use names from template files and look for matching
  names in the current environment or `.env`. They discard the file values
  and report missing names only. Repair steps describe actions for the
  operator to take.
- The API binds to IPv4 loopback, accepts local Host headers, rejects
  cross-origin browser scans, and runs one scan at a time for the startup
  directory. API clients cannot choose arbitrary paths or submit scan
  settings. Use dashboard assets from a trusted RepoDoctor build.
- Reports include local paths, dependency names, and environment variable
  names. Results live in process memory or in report exports the operator
  chooses to write. The tool has no database, telemetry, or cloud API.
