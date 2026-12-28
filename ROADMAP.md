# Roadmap

Status reflects the code on the development branch as of December 28, 2026,
verified against the source, the CLI, and the test suites (90 Pytest tests and
8 Playwright tests passing). **Done** means the feature ships in the CLI and,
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
| 06 | Live Environment Monitoring | Not started | Scans and checkpoints are on demand only; no watcher or scheduled capture |
| 07 | MCP Server | Done | `repodoctor mcp` on stdio with the optional `[mcp]` extra; five read-only tools for scans, repair plans, checkpoints, and snapshot comparison; `tests/test_mcp_server.py` |
| 08 | Pull Request Doctor | Not started | No Git diff or pull request analysis |
| 09 | Security Doctor | Not started | Security hardening covers RepoDoctor itself (redaction, loopback API, bounded reads); no checks for secrets, vulnerable dependencies, or insecure configuration in scanned projects |
| 10 | Automatic Onboarding Guide | Partial | `explain` gives per-finding next steps and Smart Repair orders manual actions; no generated end-to-end setup guide |
| 11 | Interactive Terminal UI | Not started | Rich renders static tables; no interactive TUI |
| 12 | VS Code Extension | Not started | No extension package |
| 13 | Plugin System | Not started | Checks are registered directly in `diagnostics.py`; no discovery or plugin API |
| 14 | Shareable Health Cards | Not started | No card or badge export |
| 15 | RepoDoctor Labs | Not started | No experimental feature area or flags |
| 16 | Public Interactive Demo | Partial | Landing page has a labeled simulated terminal demo; the static site can be hosted, but there is no hosted demo of the dashboard features with sample reports |
| 17 | Premium UI/UX | Partial | Redesigned landing page, docs, and dashboard (Tailwind, shadcn/ui, Motion, React Flow, mobile layout); no documented design system or accessibility audit across the newer views |
| 18 | Final Engineering Audit | Partial | The v0.1.0 audit in `docs/architecture.md` predates Features 01–05; a final audit of the full feature set is pending |

## Next recommended feature

**09 — Security Doctor.** It extends the diagnostic engine with checks that
fit the existing model: committed `.env` files and private-key or token
patterns reported by location and rule only, insecure configuration such as
Docker services published on all interfaces, and dependency advisories from
lockfiles when an offline or opt-in data source is available. Findings flow
unchanged to the CLI, API, dashboard, root causes, and MCP server.

## Known gaps carried forward

- Detect workspace packages and report findings by package in a single scan.
- Expand dependency checks to common lockfiles, Yarn Plug'n'Play, and pip
  requirement includes.
- Support Docker Desktop and rootless Docker endpoints explicitly.
- Validate the port and executable probes on Windows and macOS CI runners.
- Publish versioned distributions and document a release workflow.
- Update `CHANGELOG.md` and the module list in `docs/architecture.md` for
  Features 01–05.
