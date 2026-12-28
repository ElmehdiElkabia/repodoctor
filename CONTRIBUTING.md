# Contributing to RepoDoctor

Small fixes, reproducible diagnostic cases, and documentation improvements
are welcome. Check the [roadmap](ROADMAP.md) and existing issues before
starting a larger change. Use the [security policy](SECURITY.md) for
vulnerability reports.

## Set up the checkout

Fork and clone the repository, then create a branch from `main`. Use Python
3.11 or newer.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,dashboard,mcp,tui]'
```

On Windows PowerShell, use `py -3 -m venv .venv` and
`.venv\Scripts\Activate.ps1`.

## Make and verify a change

Keep new diagnostic checks in `repodoctor/checks/`. Treat repository contents
as data, preserve stable finding codes, and use synthetic fixtures. When
changing the report shape, update the CLI, API, and dashboard expectations,
and regenerate the demo samples with
`python apps/dashboard/scripts/generate_demo_data.py`; `tests/test_demo_data.py`
fails until you do.
The [architecture notes](docs/architecture.md) explain those boundaries.

```sh
python -m pytest
ruff check .
ruff format --check repodoctor tests examples
mypy --strict repodoctor tests
```

The port tests bind a loopback socket. For dashboard changes, use Node.js
22.13+ in the 22.x line or Node.js 24+ and run the frontend checks.

```sh
npm --prefix apps/dashboard ci --ignore-scripts
npm --prefix apps/dashboard run lint
npm --prefix apps/dashboard run typecheck
npm --prefix apps/dashboard run build
npm --prefix apps/dashboard exec -- playwright install chromium
REPODOCTOR_PYTHON="$PWD/.venv/bin/python" npm --prefix apps/dashboard run test:e2e
```

For VS Code extension changes, run its type check and tests. Setting
`REPODOCTOR_EXECUTABLE` also checks real CLI output:

```sh
npm --prefix apps/vscode-extension ci --ignore-scripts
npm --prefix apps/vscode-extension run typecheck
REPODOCTOR_EXECUTABLE="$PWD/.venv/bin/repodoctor" npm --prefix apps/vscode-extension test
```

Maintainers publish releases by following [docs/releasing.md](docs/releasing.md).

New checks whose behavior is still uncertain can start as a Labs
experiment: add an `Experiment` to `repodoctor/labs.py` with tests in
`tests/test_labs.py`, and keep its results out of `findings`. An experiment
graduates by moving into `repodoctor/checks/` with stable codes, README
documentation, and a changelog entry.

The [demo projects](examples/README.md) are useful starting points for testing
the installed CLI and dashboard by hand.

## Open a pull request

Keep changes focused and use Conventional Commits, such as
`fix: report invalid manifest fields`. Explain the user-visible behavior
and include the checks you actually ran. If a diagnostic was incorrect,
include the smallest redacted or synthetic example that illustrates it.
Review the [Code of Conduct](CODE_OF_CONDUCT.md) before participating.
