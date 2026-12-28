# Positioning

## 1. Product audit

Everything below was checked against version 0.2.0 installed from PyPI, the
source on `main`, and the CI runs. Only claims marked as working belong in
public posts.

### The problem

You clone a project, follow the README, and it does not start. The cause is
usually one of a short list: the wrong Python or Node.js version, a missing
package, an environment variable nobody told you about, a port another
program already uses, or Docker not running. Finding which one means reading
manifests, `.env.example`, Compose files, and error messages by hand. When it
works for a teammate and not for you, you also have to compare two machines
through chat messages.

RepoDoctor reads the project's own files, checks the current machine against
them, and tells you what does not match and what to try next.

### Strongest working features

| Feature | What it really does | Proof |
| --- | --- | --- |
| Diagnosis (`scan`, `explain`) | Checks Python and Node.js versions, installed dependencies, environment variable names, configured ports, Docker, Python syntax, and committed secrets. Each finding has a stable code, a file, and a recommended action. | `assets/00-terminal-explain.png`; examples in `examples/` |
| Works on My Machine (`snapshot`, `diff`) | Exports a sanitized snapshot of an environment (runtimes, dependency versions, variable *names* marked present or missing, ports, platform) and compares two of them, explaining each difference. | `assets/07-works-on-my-machine-compare.png`, produced from two real environments |
| Dependency map | Builds a graph of frameworks, services, databases, caches, and ports from `package.json`, `pyproject.toml`, `requirements.txt`, and the Compose file. Verified links come from explicit declarations; inferred links are dashed. | `assets/02-dependency-map.png` |
| Root Cause Explorer | Ranks findings by how many components they could affect through declared paths, and shows the path, for example `Host TCP 15432 → db → api → web`. Clearly labels confirmed failures versus possible effects. | `assets/03-root-cause.png`, `assets/04-root-cause-affected-path.png` |
| Onboarding checklist (`onboard`) | Turns the findings into an ordered setup list with commands, marking each step DONE or TODO for this machine. | CLI output in `demo-script.md` |
| Security Doctor | Finds credential patterns in committed files, sensitive files tracked by Git, and databases published beyond localhost in Compose, without printing secret values. | `tests/test_security.py` |
| Pull Request Doctor (`pr`) | Compares a branch's scan with a saved base report and writes an escaped Markdown summary for CI. | `tests/test_pull_request.py` |
| Local dashboard | The same report in a browser on `127.0.0.1`, bundled in the wheel, so no Node.js is needed. | Smoke-tested from the PyPI wheel |
| Other interfaces | Terminal UI (`tui`), live rescans (`watch`), read-only MCP server for AI coding agents (`mcp`, seven tools), VS Code extension (`.vsix` on the GitHub release). | Tests for each; see limitations for the extension |
| Extensibility | Opt-in plugins through Python entry points, and Labs for experimental checks that never change results or exit codes. The first Labs check, `lockfile-sync`, finds `package.json` and npm lockfile drift that makes `npm ci` fail. | `tests/test_plugins.py`, `tests/test_labs.py` |

### Most interesting technical decisions

These make good engineering posts because they are real trade-offs:

1. **It never runs the scanned project's code.** Python syntax is compiled in
   memory, never imported or executed. Subprocess probes use fixed
   arguments, timeouts, an isolated working directory, and an allowlisted
   environment.
2. **It never runs `git`.** A repository's Git config can make Git commands
   run programs (for example through `core.fsmonitor`), so RepoDoctor reads
   `.git/HEAD`, references, packed refs, and the index file directly with
   bounded parsers.
3. **Environment variables are names only.** Reports, snapshots, and
   exports record whether a variable is present, never its value. Snapshots
   use an allowlisted schema.
4. **One engine, six interfaces.** The CLI, terminal UI, local API and
   dashboard, MCP server, and VS Code extension all render one typed report.
   Checks never know how they will be shown.
5. **The local API is locked to the machine.** It binds to `127.0.0.1`,
   validates `Host` and `Origin`, and never accepts a scan path from the
   browser.
6. **Hypotheses are labeled as hypotheses.** Root causes separate what the
   scan observed from what could follow. Graph links say whether they come
   from a declaration or an inference.
7. **Checked against the real tools.** The `lockfile-sync` rule was tested
   against real `npm ci` in 12 drift scenarios, and its version-range
   matching agreed with node-semver on 1,174,464 randomized range and version
   pairs.
8. **Releases without stored secrets.** PyPI publishing uses Trusted
   Publishing (OIDC) from a tag-triggered workflow that first checks the tag
   against the version files.

### Competitive landscape (stated carefully)

| Tool or approach | What it does | How RepoDoctor differs |
| --- | --- | --- |
| `envinfo` and similar | Prints information about the installed system | RepoDoctor compares the machine with what *this project* declares and explains mismatches |
| Toolchain doctors (`flutter doctor`, `brew doctor`) | Check one tool's own setup | RepoDoctor checks a project across runtimes, dependencies, environment names, ports, and Docker |
| Version managers (asdf, mise, nvm, pyenv) | Install and switch runtime versions | RepoDoctor tells you which version the project needs and that the active one does not match; it does not install anything |
| Dev Containers, Nix | Prevent drift by defining the whole environment | Very effective, but the project has to adopt them. RepoDoctor works on a project as it is today, with no changes to the project |

Do not claim RepoDoctor replaces any of these. It is a diagnostic step that
fits next to them.

### Installation and release status

- `pip install repodoctor-local` installs 0.2.0 from PyPI (verified). The
  command is `repodoctor`. Python 3.11 or newer.
- Extras: `[dashboard]`, `[tui]`, `[mcp]`.
- GitHub release v0.2.0 attaches the wheel, sdist, and VS Code `.vsix`.
- The public demo site is built but **not deployed** yet.

### Limitations to state honestly

- Supports Python and Node.js projects only.
- CI runs on Linux only. Windows and macOS are untested in CI.
- Automatic repairs cover two narrow configuration edits. Everything else is
  guidance the developer applies. Do not say "fixes your environment".
- The Python dependency check uses the interpreter RepoDoctor runs in, so
  install it inside the project's virtual environment.
- The VS Code extension is not on the Marketplace and has not been tested
  inside a real VS Code instance (its tests use a VS Code API stand-in).
- Yarn and pnpm lockfiles are not compared yet; plugins run unsandboxed.
- The dependency map reads root manifests and the first root Compose file;
  services are not probed while running.
- It is a young project: first commit December 8, 2026.

## 2. Positioning

### Tagline

> **Find out why it doesn't run on your machine.**

Alternatives for A/B testing in posts:

- "A doctor for freshly cloned repositories."
- "From 'works on my machine' to the exact difference."

### Elevator pitch (one sentence)

RepoDoctor is an open-source, local-first CLI that reads a Python or Node.js
project's own files, checks your machine against them, and tells you exactly
what is missing (versions, packages, environment variables, ports, Docker)
and what to do next, without running the project's code.

### GitHub description (under 350 characters)

> Find out why a cloned Python or Node.js project won't run on your machine. Local-first CLI and dashboard that checks runtimes, dependencies, env var names, ports, and Docker, compares two environments, and maps root causes. Never runs project code.

### Value proposition

- **For** developers joining a project, reviewing a pull request, or
  helping a teammate whose setup broke,
- **who** lose time guessing why a project does not start,
- **RepoDoctor** is a local diagnostic tool
- **that** checks the machine against what the project declares and explains
  every mismatch with a next step,
- **unlike** generic environment printers or full environment managers,
- **it** works on any Python or Node.js project as it is, keeps secrets and
  variable values out of reports, and never executes project code.

### Recommended repository topics

Set under *About → Topics* on GitHub (lowercase, up to 20):

```
developer-tools  cli  diagnostics  developer-experience  onboarding
python  nodejs  devops  local-first  environment  troubleshooting
dependency-graph  docker  mcp  vscode-extension  open-source
```

### Social preview image

GitHub shows a social preview when the repository link is shared. Upload one
under *Settings → General → Social preview* (1280 × 640 px). Recommended
layout: the wordmark and tagline on the left, a crop of
`assets/04-root-cause-affected-path.png` on the right, on the dark background
below.

## 3. Visual identity

Take every value from the shipped dashboard so the launch material matches
the product.

| Element | Value |
| --- | --- |
| Background | `#0b0c0d` |
| Card | `#111314` |
| Border | `#272b29` |
| Text | `#f2f3f2`, secondary `#a1a6a4` |
| Accent (brand, passed) | Mint `#72e4b2`, with `#102519` text on mint |
| Failed | `#ff9da6` |
| Warning | `#ebc77f` |
| Type | Geist Sans for headings and text, Geist Mono for commands |
| Logo | The `>_` prompt mark in a mint-outlined square, followed by "RepoDoctor" |

Rules for launch visuals:

- Dark background, one accent color. Mint marks what works, pink what fails.
- Show real output only. Crop screenshots; never edit the numbers in them.
- Commands in Geist Mono with a mint `$` prompt.
- Keep a single sentence of text on any image, and make it readable on a
  phone.
- Add alt text to every image you post, describing what the screenshot shows.
