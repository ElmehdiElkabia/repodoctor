# RepoDoctor

RepoDoctor checks a Python repository for source syntax errors and malformed
`pyproject.toml` files. It reports unreadable files and directories, and warns
when it finds no Python sources or project metadata.

## Usage

Use Python 3.11 or newer. Run from this checkout, or install the package to use
the `repodoctor` command from anywhere.

```sh
python3 -m repodoctor /path/to/project
python3 -m pip install .
repodoctor --json /path/to/project
```

The path defaults to the current directory. The scan skips hidden directories,
`__pycache__`, `build`, `dist`, `node_modules`, and `venv`. It skips symlinked
source files and does not follow symlinked subdirectories. Syntax is checked
against the Python interpreter running RepoDoctor, without importing or
executing project code. The metadata check parses TOML and verifies that
`build-system`, `project`, and `tool` are tables when present.

Exit codes are `0` for a report without errors, `1` for diagnostic errors, and
`2` for invalid arguments or an inaccessible target directory.

## Development

```sh
python3 -m unittest discover -s tests -v
```
