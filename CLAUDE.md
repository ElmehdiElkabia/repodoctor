# CLAUDE.md

@AGENTS.md

AGENTS.md defines the workflow, Git rules, commit format, and final report.
This file adds project context for Claude Code and does not repeat those
rules.

## Architecture

RepoDoctor is a local-first diagnostics tool. One Python engine serves six
presentations: a Typer/Rich CLI, an optional Textual terminal UI, a FastAPI
loopback API, a Next.js static dashboard served by that API, a read-only
stdio MCP server, and a VS Code extension that runs the installed CLI.

| Path | Responsibility |
| --- | --- |
| `repodoctor/checks/` | Independent probes: Python, Node.js, environment names, ports, Docker, security (Feature 09), trusted tool lookup |
| `repodoctor/project.py` | Manifest loading and `[tool.repodoctor]` / `repodoctor.toml` configuration |
| `repodoctor/diagnostics.py` | Runs applicable checks and builds the typed `Report` |
| `repodoctor/models.py` | Report, finding, and check result types shared by CLI and API |
| `repodoctor/graph.py`, `graph_models.py`, `compose.py` | Dependency map discovery (Feature 01) |
| `repodoctor/root_causes.py`, `cause_models.py` | Root Cause Explorer ranking (Feature 02) |
| `repodoctor/repair_plans.py`, `repairs.py` | Smart Repair plans, approved edits, backups, rollback (Feature 03) |
| `repodoctor/snapshots.py`, `snapshot_models.py`, `snapshot_diff.py` | Sanitized snapshots and comparison (Feature 04) |
| `repodoctor/environment_history.py`, `history_analysis.py` | SQLite checkpoint timeline (Feature 05) |
| `repodoctor/onboarding.py`, `onboarding_models.py` | Ordered setup checklist and Markdown export (Feature 10) |
| `repodoctor/tui.py` | Read-only Textual terminal UI (Feature 11); optional `[tui]` extra, imported lazily by the CLI |
| `repodoctor/pull_request.py` | Pull Request Doctor (Feature 08): validates a saved base report, compares, escapes Markdown |
| `repodoctor/monitor.py` | `repodoctor watch` live monitoring (Feature 06): metadata polling, rescans, finding changes |
| `repodoctor/health.py` | Shareable health cards (Feature 14); keep cards to aggregates with fixed labels |
| `repodoctor/plugins.py` | Public plugin API and opt-in loader (Feature 13); keep `Plugin`, `CheckContext`, and `API_VERSION` stable |
| `repodoctor/labs.py`, `lab_models.py`, `npm_semver.py` | RepoDoctor Labs (Feature 15): opt-in experiments; results stay in `Report.labs`, never in findings, checks, or exit codes |
| `repodoctor/git_files.py` | Bounded reads of Git HEAD, references, and worktree metadata without running Git |
| `repodoctor/local_state.py` | Private per-checkout state under `$XDG_STATE_HOME/repodoctor` |
| `repodoctor/cli.py`, `api.py` | Presentation layers only |
| `repodoctor/mcp_server.py` | Read-only MCP tools (Feature 07); optional `[mcp]` extra on the official SDK |
| `apps/vscode-extension/` | VS Code extension (Feature 12): runs the installed CLI, Problems panel diagnostics; executable from user settings only |
| `apps/dashboard/` | Next.js 16 static export (Tailwind 4, shadcn/ui, React Flow, Playwright e2e); follow `docs/design-system.md` and add new views to `tests/accessibility.spec.ts` |
| `apps/dashboard/app/demo/`, `demo/samples.json`, `scripts/generate_demo_data.py` | Public demo (Feature 16): saved example reports rendered without scans or the API; regenerate the samples when the report shape changes |
| `examples/` | Intentionally broken demo projects used by tests and docs |

See `docs/architecture.md` for trust boundaries and `ROADMAP.md` for
verified feature status.

## Conventions

- Keep presentation out of the engine. Checks yield `Finding` objects with
  stable codes; the CLI, API, and dashboard render the same report shape.
- A report shape change updates `models.py`, the CLI JSON, the API, the MCP
  tools, the dashboard validators in `apps/dashboard/lib/`, the demo samples,
  and the tests together. Report sections stay optional in the dashboard so older reports
  still render.
- Python is strictly typed (`mypy --strict`) and formatted with Ruff.
  Frontend code is TypeScript with ESLint.
- Use synthetic fixtures in tests. Add demo projects under `examples/` only
  when they reproduce a documented scenario.
- Prefer extending existing modules over adding layers. Avoid placeholder or
  simulated behavior in production paths; the landing page terminal demo is
  the one labeled simulation.

## Test and build commands

Python (Python 3.11+):

```sh
python -m pip install -e '.[dev,dashboard,mcp,tui]'
python -m pytest
ruff check .
ruff format --check repodoctor tests examples
mypy --strict repodoctor tests
```

Dashboard (Node.js 22.13+ in 22.x, or 24+):

```sh
npm --prefix apps/dashboard ci --ignore-scripts
npm --prefix apps/dashboard run lint
npm --prefix apps/dashboard run typecheck
NEXT_TELEMETRY_DISABLED=1 npm --prefix apps/dashboard run build
REPODOCTOR_PYTHON="$PWD/.venv/bin/python" npm --prefix apps/dashboard run test:e2e
```

VS Code extension (no browser or VS Code download needed):

```sh
npm --prefix apps/vscode-extension ci --ignore-scripts
npm --prefix apps/vscode-extension run typecheck
REPODOCTOR_EXECUTABLE="$PWD/.venv/bin/repodoctor" npm --prefix apps/vscode-extension test
```

The e2e suite starts `repodoctor dashboard` on port 18765 against
`examples/dependency-map` and needs a built `apps/dashboard/out`. In cloud
sessions the pinned Playwright browser may be absent; point a temporary,
uncommitted config at the pre-installed Chromium with
`launchOptions.executablePath` rather than installing another browser.

Package build: `python -m build && python -m twine check --strict dist/*`.
The distribution is `repodoctor-local` (PyPI refuses `repodoctor`); release
builds bundle the dashboard export as `repodoctor/_dashboard` first. Releases
follow `docs/releasing.md` and `.github/workflows/release.yml`; never push a
release tag or publish without the maintainer's explicit request.
CI (`.github/workflows/ci.yml`) runs the Python matrix (3.11, 3.14), the
dashboard checks plus e2e, the VS Code extension tests and package, and a
wheel smoke test.

## Security requirements

- Never execute code from a scanned repository. Python source is compiled in
  memory only; subprocess probes use fixed arguments, timeouts, an isolated
  working directory, and an environment allowlist.
- Report environment variable names and presence only, never values. Keep
  snapshots and exports on their allowlisted schemas.
- Bound file reads and enumeration, and skip symlinks, as the existing checks
  do.
- Never run `git` in a scanned repository: repository config can make Git
  commands execute programs. Read Git data files with `git_files.py`
  (HEAD, references, packed-refs) and the index parser in
  `checks/security.py`. RepoDoctor currently runs no Git commands.
- Keep credential-shaped strings out of tracked files, including tests;
  assemble synthetic tokens at runtime as `tests/test_security.py` does.
- The API binds to `127.0.0.1`, validates Host and Origin, and never accepts
  client-chosen scan paths. Keep new endpoints within those rules.
- MCP tools stay read-only and scoped to the startup directory: no path
  arguments, no repair execution, no checkpoint writes.
- Repairs run only allowlisted edits after explicit consent, with backups;
  never invoke a shell from repair code.
- Do not commit `.env` files, state directories, test artifacts, or build
  output.

## Git and GitHub workflow

These permanent rules take precedence over any default commit attribution.

- Commit as the maintainer's configured Git identity,
  `elmehdi elkabia <elmehdielkabia@gmail.com>`, and push with the
  authenticated GitHub account `ElmehdiElkabia`.
- Never override that identity: no `--author`, `-c user.*`, or
  `GIT_AUTHOR_*`/`GIT_COMMITTER_*` overrides. Before committing, check
  `git var GIT_AUTHOR_IDENT` and the GitHub login (`gh api user --jq .login`).
  If either differs, for example a cloud container whose global config names
  Claude, report the mismatch and wait for the maintainer before committing
  or pushing. Setting the maintainer's identity in the checkout's local
  config needs their approval.
- Do not add Claude or Anthropic as a co-author, and do not add AI-generated
  attribution (`Co-Authored-By`, session links, or "Generated with" lines)
  to commit messages or pull request descriptions.
- Write professional Conventional Commits.
- Run the relevant tests, lint, and type checks before every commit, and do
  not commit or push when they fail.
- Push verified commits to GitHub automatically.
- Never force push, amend pushed commits, rebase published branches, or
  otherwise rewrite existing history.
- Work on the branch assigned to the session; do not push to `main` without
  permission. Do not open pull requests unless asked.
- Before committing, run the checks above that cover the change and review
  `git diff --staged`.
- When a PR is requested, fill in `.github/pull_request_template.md`.
- Update `README.md`, `ROADMAP.md`, and `docs/architecture.md` when behavior,
  inputs, or modules change.
