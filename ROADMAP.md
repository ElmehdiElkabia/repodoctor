# Roadmap

Status reflects the code on the development branch as of December 28, 2026,
verified against the source, the CLI, and the test suites (300 Pytest tests, 22 Playwright tests, and
16 extension tests passing). **Done** means the feature ships in the CLI and,
where applicable, the API and dashboard, with automated coverage.
**Partial** means some groundwork exists but the feature as described does
not. **Not started** means no implementation exists.

## MVP (v0.1.0)

- [x] Detect Python and Node.js projects and check their local runtimes.
- [x] Diagnose missing dependencies, environment variables, ports, and Docker.
- [x] Provide CLI explanations and JSON exports.
- [x] Serve an interactive dashboard and API on localhost.
- [x] Verify the Python and dashboard builds in CI.

## Feature status

| # | Feature | Status | Evidence or gap |
| --- | --- | --- | --- |
| 01 | Interactive Dependency Map | Done | `graph.py`, `compose.py`; `dependency_map` in CLI/API JSON; dashboard map with search, filters, zoom; `tests/test_graph.py`, `dependency-map.spec.ts` |
| 02 | Root Cause Explorer | Done | `root_causes.py`; `root_causes.hypotheses` in JSON; dashboard explorer with map highlights; `tests/test_root_causes.py`, `root-cause-explorer.spec.ts` |
| 03 | Smart Repair Mode | Done | `repodoctor fix` dry run, interactive apply, history, rollback; two allowlisted TOML edits; read-only `POST /api/repairs`; `tests/test_repairs.py`, `smart-repair.spec.ts` |
| 04 | Works on My Machine Mode | Done | `repodoctor snapshot --output` and `repodoctor diff A B`; schema v1 with strict import; dashboard **Compare**; `tests/test_snapshots.py`, `snapshot-comparison.spec.ts` |
| 05 | Environment Time Machine | Done | SQLite checkpoints, `history` retention/delete/export, `diff --previous/--from/--to`; dashboard **History**; `tests/test_environment_history.py`, `environment-history.spec.ts` |
| 06 | Live Environment Monitoring | Done | `monitor.py`; `repodoctor watch` polls file metadata, settles, and rescans on changes and on an interval; reports new and resolved findings and regressions; `--record` checkpoints, `--json` events, `--count`; `tests/test_monitor.py`. Terminal only, no dashboard live view |
| 07 | MCP Server | Done | `repodoctor mcp` on stdio with the optional `[mcp]` extra; read-only tools for scans, repair plans, onboarding, health cards, checkpoints, and snapshot comparison; `tests/test_mcp_server.py` |
| 08 | Pull Request Doctor | Done | `pull_request.py`; `repodoctor pr --base` compares a scan with a saved base report: introduced, resolved, and unchanged findings and check status changes; escaped `--markdown` comment, `--json`, `--fail-on`; GitHub Actions example; `tests/test_pull_request.py`. Does not post comments itself |
| 09 | Security Doctor | Done | `checks/security.py`: committed credential patterns, Git-tracked sensitive files read from the index without running Git, and Compose data stores published beyond loopback; `security` and `security_exclude` settings; `tests/test_security.py`. Dependency advisories are out of scope offline |
| 10 | Automatic Onboarding Guide | Done | `onboarding.py`; `repodoctor onboard` with terminal, `--json`, and committable `--markdown` output; `onboarding` in scan JSON; dashboard **Onboarding** tab; MCP `get_onboarding_guide`; `tests/test_onboarding.py`, `onboarding.spec.ts` |
| 11 | Interactive Terminal UI | Done | `tui.py` on Textual via the optional `[tui]` extra; `repodoctor tui` with Findings (checks, filtered findings, details), Onboarding, and Repairs preview tabs; rescan and file watching; `tests/test_tui.py`. Read-only: repairs are applied with `repodoctor fix` |
| 12 | VS Code Extension | Done | `apps/vscode-extension`: runs the installed CLI on each trusted workspace folder, Problems panel diagnostics at file and line, rescan on save, status bar counts, onboarding and repair preview commands; user-only executable setting; Node tests with a VS Code API stand-in and real CLI output; CI packages a `.vsix`. Not published to the Marketplace; no test in a real VS Code instance |
| 13 | Plugin System | Done | `plugins.py`: `repodoctor.checks` entry points enabled by name with `plugins` and `plugin_settings`; validated, namespaced, capped findings; `REPODOCTOR_NO_PLUGINS`; `repodoctor plugins`; example package in `examples/plugins/codeowners`; `tests/test_plugins.py`. Plugin code is not sandboxed |
| 14 | Shareable Health Cards | Done | `health.py`; `repodoctor card` with card SVG, badge SVG, Markdown, and JSON; `POST /api/health-card`; dashboard **Health card** tab; MCP `get_health_card`; aggregates only with fixed check labels; `tests/test_health.py`, `health-card.spec.ts` |
| 15 | RepoDoctor Labs | Done | `labs.py`, `lab_models.py`: opt-in `labs = [...]` experiments reported in a separate `labs` section that never changes findings, checks, or exit codes; failures and bad settings become notices; `repodoctor labs`; Labs section in the CLI and a dashboard panel. First experiment `lockfile-sync` reproduces the `npm ci` lockfile check with strict npm semver matching (`npm_semver.py`) verified against node-semver and against real `npm ci` runs; `tests/test_labs.py`, `tests/test_npm_semver.py`, `labs.spec.ts` |
| 16 | Public Interactive Demo | Done | `/demo/` renders every dashboard view and a snapshot comparison from real reports of the three example projects, bundled into the static site with no API or scans; `apps/dashboard/scripts/generate_demo_data.py` regenerates them in a clean environment; `tests/test_demo_data.py` catches stale or machine-specific samples; `demo.spec.ts` runs with the API blocked; manual GitHub Pages workflow with a configurable base path. Not yet deployed: Pages must be enabled and the workflow started |
| 17 | Premium UI/UX | Done | Redesigned landing page, docs, and dashboard (Tailwind, shadcn/ui, Motion, React Flow, mobile layout); `docs/design-system.md` (tokens with measured contrast, components, states, status vocabulary, motion, terminal output, accessibility checklist); WCAG 2.2 AA audit with axe-core on every page and dashboard view in `accessibility.spec.ts`; announced scan, repair, health card, and comparison results; keyboard selection of dependency map nodes; 3:1 form field outlines; global reduced motion. Not yet tested with a screen reader |
| 18 | Final Engineering Audit | Done | Full feature audit in `docs/architecture.md`: trust boundary review of every presentation, removal of the last Git invocation (`git_files.py`, `tests/test_git_files.py`), documentation drift fixed, verification on Python 3.11 and 3.13, dependency audits, and recorded remaining risks |

## Next recommended step

**Publish 0.2.0.** The release is prepared: versions are 0.2.0, the
changelog and [release notes](docs/releases/0.2.0.md) are written, the wheel
bundles the dashboard, and `.github/workflows/release.yml` publishes on a
`v*` tag. The Python distribution is `repodoctor-local`, because PyPI treats
`repodoctor` as the same name as the unrelated `repo-doctor` project. What
remains needs the maintainer's accounts: the one-time PyPI and GitHub
environment setup in [docs/releasing.md](docs/releasing.md), merging to
`main`, and pushing the `v0.2.0` tag. Until then the documented
`pip install repodoctor-local` does not work.

After the release, new work can start as Labs experiments: Yarn and pnpm
lockfiles for `lockfile-sync`, and workspace package detection, are the
strongest candidates. Windows and macOS CI runners are the largest testing
gap.

## Known gaps carried forward

- Detect workspace packages and report findings by package in a single scan.
- Expand dependency checks to Yarn and pnpm lockfiles (npm lockfiles are
  covered by the `lockfile-sync` Labs experiment), Yarn Plug'n'Play, and pip
  requirement includes.
- Support Docker Desktop and rootless Docker endpoints explicitly.
- Validate the port and executable probes on Windows and macOS CI runners.
- Publish 0.2.0 to PyPI (see Next recommended step).
- Run plugins with a timeout or in a separate process.
- Read commits in Git repositories that use the reftable format.
- Publish the VS Code extension and test it in a real VS Code instance.
- Deploy the public demo: enable GitHub Pages with the GitHub Actions source
  and run the **Public demo** workflow.
- Test the dashboard with NVDA, VoiceOver, and Orca; automated checks cover
  only part of WCAG.
