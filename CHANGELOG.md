# Changelog

## 0.1.0 release candidate

The first tagged public release will establish the CLI, report schema, and
local dashboard as RepoDoctor’s starting point.

- Detect Python and Node.js projects. Check runtime compatibility, direct
  dependencies, missing environment variable names, configured TCP ports,
  Docker availability, and Python syntax.
- Provide `scan`, `explain`, and `dashboard` commands, structured JSON, and
  per-check results with suggested next actions.
- Serve an optional FastAPI and Next.js dashboard on loopback with filtering
  and JSON export.
- Add reproducible onboarding demos, contributor documentation, and CI
  coverage for Python, the static frontend, and wheel installation.

See the [v0.1.0 release notes draft](docs/releases/0.1.0.md) for installation
and scope.
