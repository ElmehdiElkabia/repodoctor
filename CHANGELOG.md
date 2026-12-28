# Changelog

## 0.2.0

First release published to PyPI.

- Publish the Python package as `repodoctor-local`, because PyPI treats
  `repodoctor` as the same name as an unrelated project. Install with
  `pip install repodoctor-local`; the `repodoctor` command and Python package
  keep their names. Plugins should depend on `repodoctor-local>=0.2.0`.
- Bundle the built dashboard in the wheel, so `repodoctor dashboard` works
  from a PyPI install without Node.js or a checkout.
- Add a tag-driven release workflow that tests, builds, publishes to PyPI
  with Trusted Publishing, and attaches the wheel, source distribution, and
  VS Code extension package to the GitHub release.
- Add the dependency map, Root Cause Explorer, Smart Repair, snapshots and
  comparison, and the Environment Time Machine (Features 01–05).
- Add `repodoctor watch` live monitoring with optional checkpoints
  (Feature 06).
- Add a read-only MCP server with the optional `[mcp]` extra (Feature 07).
- Add `repodoctor pr` to compare a branch with a saved base report and write
  an escaped pull request comment (Feature 08).
- Add the security check for committed credentials, tracked sensitive files,
  and exposed Compose data stores (Feature 09).
- Add `repodoctor onboard` and onboarding in the report, dashboard, and MCP
  server (Feature 10).
- Add `repodoctor tui` with the optional `[tui]` extra (Feature 11).
- Add a VS Code extension that shows findings in the Problems panel
  (Feature 12).
- Add an opt-in plugin system and an example plugin (Feature 13).
- Add shareable health cards as SVG, badge, Markdown, and JSON (Feature 14).
- Add RepoDoctor Labs: opt-in experiments with `labs = [...]`, reported in a
  separate section that never changes findings or exit codes, the
  `repodoctor labs` command, and a dashboard panel. The first experiment,
  `lockfile-sync`, finds package.json and npm lockfile drift that makes
  `npm ci` refuse to install (Feature 15).
- Add an interactive demo at `/demo/` with real reports of the example
  projects, a script that regenerates them, and a manual GitHub Pages
  workflow (Feature 16).
- Document the design system and audit the dashboard against WCAG 2.2 AA:
  announce results to screen readers, open dependency map nodes with the
  keyboard, strengthen form field outlines, honor reduced motion everywhere,
  and check every view with axe-core in CI (Feature 17).
- Read the Time Machine's Git HEAD commit from Git's files instead of running
  `git`, so RepoDoctor no longer runs Git commands.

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
