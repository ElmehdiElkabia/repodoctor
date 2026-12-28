# DEV Community and Hashnode article

Publish on DEV first, then cross-post to Hashnode with the canonical URL set to
the DEV article (Hashnode: *Article settings → "Are you republishing?" →
Original URL*), so search engines don't treat them as duplicates.

Image links below point to `main`. They work only after the marketing branch is
merged; until then, upload the files from `assets/` directly in the editor.

**DEV front matter:**

```yaml
---
title: "It works on my machine: building a tool that tells you why it doesn't work on yours"
published: false
description: "How RepoDoctor checks a cloned Python or Node.js project against your machine without running its code, and what I learned building it as a student."
tags: python, opensource, devtools, security
cover_image: https://raw.githubusercontent.com/ElmehdiElkabia/repodoctor/main/marketing/assets/04-root-cause-affected-path.png
---
```

Set `published: true` only after your final review.

---

## Article

You clone a project, read the README, run the install command, start the app,
and get an error. Then a different error. Thirty minutes later you find out the
project needs Node 20 and you have Node 22, or that a `DATABASE_URL` variable
nobody mentioned has to exist.

I'm a software engineering student at 1337 (42 Network) in Morocco, and this
happened in almost every group project I joined. So I built
[RepoDoctor](https://github.com/ElmehdiElkabia/repodoctor), an open-source CLI
that reads a project's own files, checks your machine against them, and tells you
what doesn't match and what to try next.

This post covers what it does, the design rules that shaped it, and what I
learned shipping it.

### Trying it

```sh
pip install repodoctor-local
cd path/to/a/project
repodoctor explain .
```

Here is real output for one of the deliberately broken example projects in the
repository:

![repodoctor explain output listing seven errors with files and recommended actions](https://raw.githubusercontent.com/ElmehdiElkabia/repodoctor/main/marketing/assets/00-terminal-explain.png)

Each finding has a stable code (`missing-python-dependency`, `port-occupied`,
`docker-unavailable`), the file that declared the requirement, and a
recommended action. `repodoctor scan . --json` gives the same report for
scripts and exits with status 1 when there are errors, so it also works as a
CI check.

What it checks today:

- **Runtimes:** the active Python against `requires-python` or
  `.python-version`; Node.js against `package.json` engines, `.nvmrc`, or
  `.node-version`.
- **Dependencies:** installed Python packages and versions, and direct Node.js
  dependencies in `node_modules`.
- **Environment:** variable names from `.env.example`, `.env.sample`, or
  `.env.template`, compared with your shell and local `.env`. Names only.
- **Ports and Docker:** configured TCP ports already in use, and whether the
  Docker daemon responds.
- **Security:** credential patterns in committed files, sensitive files tracked
  by Git, and Compose databases published beyond localhost.

### Settling "works on my machine"

The feature I use most compares two environments. Each person exports a
snapshot:

```sh
repodoctor snapshot -o mine.json
```

Then one command compares them:

```sh
repodoctor diff theirs.json mine.json
```

![Snapshot comparison showing Flask available in one environment and missing in the other, and an environment variable present in one and missing in the other](https://raw.githubusercontent.com/ElmehdiElkabia/repodoctor/main/marketing/assets/07-works-on-my-machine-compare.png)

The snapshot records runtimes, dependency versions, ports, platform, and
whether each required variable is *present* or *missing*. It never records
values, so it's safe to paste into an issue. The schema is allowlisted: fields
that aren't on the list never reach the file.

### From a list of errors to a root cause

Seven errors are less useful if you don't know which one to fix first. RepoDoctor
builds a dependency map from `package.json`, `pyproject.toml`,
`requirements.txt`, and the Compose file: frameworks, services, databases,
caches, and ports.

![Dependency map of a demo project with frameworks, services, and ports](https://raw.githubusercontent.com/ElmehdiElkabia/repodoctor/main/marketing/assets/02-dependency-map.png)

Links declared in your files (a `depends_on`, a published port) are drawn as
solid "verified" lines. Links it only infers, for example from a PostgreSQL
client library, are dashed.

The Root Cause Explorer then ranks failures by how many components they could
reach through declared paths. In the demo, a process holds port 15432, which the
database publishes. The path is `Host TCP 15432 → db → api → web`:

![Root Cause Explorer highlighting the path from the occupied port through the database and API to the web service](https://raw.githubusercontent.com/ElmehdiElkabia/repodoctor/main/marketing/assets/04-root-cause-affected-path.png)

One rule I kept strictly: the scan observed the busy port; it did not observe
the API failing. So the UI labels the port as a *confirmed failure* and the rest
as *potential impact*. A diagnostic tool that overstates loses trust quickly.

### Design rule 1: the scanned project is data, never code

RepoDoctor runs on repositories you just cloned, which you shouldn't trust yet.
So:

- Python files are compiled in memory to check syntax. They are never imported
  or executed.
- The only external commands are fixed probes such as `node --version` and
  `docker version` against the default local endpoint. They run with a
  timeout, an isolated working directory, and an allowlisted environment.
  Python's version comes from the interpreter RepoDoctor itself runs in.
- Reads are bounded in size and count, and symlinks are skipped.

### Design rule 2: never run git inside the repository

This one surprised me. A repository can carry Git configuration that makes Git
commands execute programs, for example through `core.fsmonitor`. Running
`git status` in an untrusted checkout is therefore not as harmless as it looks.

RepoDoctor runs no Git commands at all. It reads `.git/HEAD`, loose references,
`packed-refs`, and the binary index file with small, bounded parsers, which is
enough to know the current commit and which files are tracked.

### Design rule 3: one engine, many interfaces

Every check produces `Finding` objects with stable codes inside one typed
report. Six interfaces render that same report:

- the CLI (Typer and Rich),
- a terminal UI (Textual),
- a local web dashboard (FastAPI serving a static Next.js export),
- a VS Code extension that runs the installed CLI,
- `repodoctor pr`, which compares a branch with a saved base report for CI,
- an MCP server, so AI coding agents can ask the same questions read-only.

Because checks never know how they're displayed, adding an interface never
changes a check. The dashboard's API binds to `127.0.0.1`, validates `Host` and
`Origin`, and never takes a scan path from the browser.

### Testing against the real thing

My first version of an npm lockfile check compared text in `package.json` with
the lockfile. It was wrong: real `npm ci` accepts many cases that look
different (`^7.0.0` versus `7.x`, a dependency moved between sections). I
rebuilt it around the rule npm actually applies: every declared dependency
needs a locked version that satisfies its range. Then I tested it against real
`npm ci` in 12 drift scenarios, and fuzzed the version-range matching against
the official node-semver library on 1,174,464 random range and version pairs
with no disagreements.

The check still lives in "Labs", an opt-in area whose results never affect the
main report or exit codes, until it has more real-world use.

### What I learned

1. **Security decisions come first.** "Never run git" changed the architecture
   much more than any feature did.
2. **Label facts and guesses differently.** Confirmed versus possible,
   declared versus inferred.
3. **A reference implementation beats intuition.** Compare with the real tool
   whenever one exists.
4. **Tests must not depend on the machine.** A test passed in my container and
   failed on GitHub Actions because the runners have Docker running. The fix
   was to compute the expected result from the scan instead of hardcoding it.
5. **AI makes you faster, not less responsible.** I built RepoDoctor with
   Claude Code as a pair programmer. It let me build far more than I could
   alone in the same time, but every design constraint, review, and release
   decision was still mine, and the 300 Python tests and browser tests with
   accessibility checks are what keep the claims honest.

### Limitations

RepoDoctor is young. It supports Python and Node.js only, CI runs on Linux, the
automatic repairs cover just two small configuration edits (everything else is
guidance), the Python dependency check uses the interpreter it runs in, and the
VS Code extension isn't on the Marketplace yet.

### Try it and tell me what's wrong

```sh
pip install repodoctor-local
repodoctor explain .
```

The code is MIT-licensed on GitHub:
[ElmehdiElkabia/repodoctor](https://github.com/ElmehdiElkabia/repodoctor).
False positives, missing checks, and security questions are the most useful
feedback I can get.

I'm also looking for a 6-month Software Engineering PFE internship. If your team
works on developer tools, backend, or platform engineering, I'd love to talk.
