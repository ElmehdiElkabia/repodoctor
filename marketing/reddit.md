# Reddit

Rules were checked on December 28, 2026. Reddit could not be opened directly
from the environment that prepared this file, so the rules come from
third-party summaries ([sources in launch-strategy.md](launch-strategy.md#sources-for-community-rules)).
**Read each community's sidebar and pinned posts before posting**; they are the
authority.

## General rules for every post

- Say in the first lines that you built and maintain RepoDoctor.
- Ask for technical feedback. Do not ask for stars or upvotes.
- Post from an account that already takes part in the community.
- Space posts out: one community per day at most (see the calendar).
- Reply to every comment, including critical ones, and stay for at least two
  hours after posting.
- Reddit's sitewide rules forbid AI-generated content presented as
  human-written, and several communities ban LLM-written posts. These drafts
  were written with AI help: **rewrite them in your own words** before posting,
  and keep the disclosure that the project was built with an AI assistant.

## Eligibility

| Community | Post? | Reason |
| --- | --- | --- |
| r/Python | Yes | Python CLI on PyPI. Use the Showcase format below |
| r/SideProject | Yes | Built for side projects |
| r/opensource | Yes | MIT-licensed; use the "Promotional" flair |
| r/coolgithubprojects | Yes | Hosted on GitHub |
| r/devops | Weekly thread only | Standalone self-promotion is removed; a comment in the weekly self-promotion thread is allowed with disclosure at the top |
| r/programming | **No** | The rules ban product promotion and "I made this" project posts, and ban LLM-written text. A hand-written technical article (for example, why the tool never runs git) could fit later, without a project pitch |
| r/selfhosted | **No** | RepoDoctor is not self-hosted server software, and projects under three months old are limited to the New Project megathread. Posting there would be off-topic |

---

## r/Python

**Best angle:** a Python engineering story: a CLI that inspects untrusted
projects safely, strict typing, Typer/Rich/Textual/FastAPI, and distribution
with a bundled web dashboard. Python readers care about the target audience
and how it compares to existing tools, which the rules require anyway.

**Flair:** Showcase (the exact name may vary, for example "Showcase" or
"Resource"; choose the showcase flair the sidebar names).
**Format:** text post. Images go inside the body, not as an image post.
**Rules to respect:** the three sections below are required for showcase
posts; no low-effort posts; disclose that it's yours.

**Title:**

```text
RepoDoctor: a CLI that explains why a cloned Python or Node.js project won't run on your machine
```

**Body:**

```markdown
Hi r/Python, I'm a software engineering student and I built and maintain
RepoDoctor. It's MIT-licensed and on PyPI as `repodoctor-local` (the name
`repodoctor` was taken on PyPI).

## What My Project Does

You run it in a project folder and it checks your machine against what the
project declares:

- the active Python against `requires-python` / `.python-version`, and Node.js
  against `package.json` engines / `.nvmrc`
- installed packages and versions against the declared dependencies
- environment variable names from `.env.example` (it reports *names* as present
  or missing, never values)
- configured ports already in use, and whether Docker is running
- Python syntax (compiled in memory, never imported), plus committed secrets

    pip install repodoctor-local
    repodoctor explain .

Every finding has a stable code, the file it came from, and a next step. There's
also `repodoctor snapshot` + `repodoctor diff` to compare two machines when
something "works for me", and a local dashboard (bundled in the wheel) with a
dependency map and a root-cause view.

## Target Audience

Developers setting up an existing project, people reviewing a teammate's
environment problem, and maintainers who want a quick setup check in CI
(`repodoctor scan --json` exits 1 on errors). It's young (first release this
month), supports Python and Node.js only, and CI covers Linux on Python 3.11
and 3.14. I'd call it usable for real projects but not battle-tested yet.

One thing to know: the Python dependency check uses the interpreter RepoDoctor
runs in, so install it inside the project's virtual environment.

## Comparison

- `envinfo` and similar tools print what's installed; RepoDoctor compares it
  with what this project needs and explains mismatches.
- pyenv/uv/mise/asdf install and switch versions; RepoDoctor doesn't install
  anything, it tells you what doesn't match.
- Dev Containers and Nix prevent drift when a project adopts them; RepoDoctor
  works on a project as it is.

## Some implementation details people here might like

- It never executes the scanned project's code, and never runs `git` in it
  (repository config can make git run programs), so it parses `.git/HEAD`,
  refs, packed-refs, and the index directly.
- Typed with `mypy --strict`, 300 pytest tests, Ruff, Typer + Rich for the CLI,
  Textual for the TUI, FastAPI for the local API (bound to 127.0.0.1 with
  Host/Origin checks).
- Releases use PyPI Trusted Publishing from a tag-triggered workflow.

I built it with Claude Code as an AI pair programmer and reviewed and tested
everything that shipped.

Repo: https://github.com/ElmehdiElkabia/repodoctor

I'd really appreciate feedback, especially false positives on your projects or
checks you'd expect that are missing.
```

---

## r/SideProject

**Best angle:** the personal story, the problem everyone recognizes, and what
you learned shipping it as a student.
**Flair:** none (the community does not use post flair).
**Rules to respect:** clear title that says what it is; don't repost the same
project within a month without a significant update.

**Title:**

```text
I built RepoDoctor: one command that tells you why a project "works on their machine" but not yours
```

**Body:**

```markdown
I'm a software engineering student at 1337 (42 Network) in Morocco, and this is
my side project. I built it and I maintain it.

The problem: you clone a project from a teammate or from GitHub, follow the
README, and it doesn't start. Usually it's the wrong Node or Python version, a
missing package, an undocumented environment variable, a busy port, or Docker
not running, but finding which one takes forever.

RepoDoctor reads the project's files (package.json, pyproject.toml, .nvmrc,
.env.example, compose.yaml) and checks your machine against them. Each problem
comes with a next step.

    pip install repodoctor-local
    repodoctor explain .

The feature I'm proudest of: you and your teammate each export a snapshot, and
`repodoctor diff` shows exactly what's different between your two environments.
Variable values are never stored, only "present" or "missing".

There's also a local dashboard with a dependency map that shows how one problem
(say, port 15432 already taken) can block the database, then the API, then the
frontend.

[Image: assets/07-works-on-my-machine-compare.png]

What I learned:
- Treat scanned repos as untrusted: it never runs their code, and doesn't even
  run git inside them.
- Test against the real thing: my npm lockfile check was wrong until I compared
  it with real `npm ci`.
- Shipping (packaging, release workflow, PyPI) is half the work.

I built it with Claude Code as an AI pair programmer. It's open source (MIT),
Python + Node.js projects only for now.

https://github.com/ElmehdiElkabia/repodoctor

What would make this useful for your projects? Honest criticism welcome.
```

---

## r/opensource

**Best angle:** the open-source side: MIT license, how to contribute, plugin
API, good first issues, transparent limitations.
**Flair:** Promotional.
**Rules to respect:** license must be open source (MIT); keep self-promotion a
small share of your activity in the community.
**Before posting:** open the `good first issue` issues from the pre-launch checklist; the body says they exist.

**Title:**

```text
RepoDoctor: an MIT-licensed tool that diagnoses why a project won't run locally, looking for feedback and contributors
```

**Body:**

```markdown
Disclosure: I'm the author and maintainer.

RepoDoctor is a local-first CLI and dashboard that checks a Python or Node.js
project's requirements (runtimes, dependencies, environment variable names,
ports, Docker) against your machine and explains each mismatch. It can also
compare two environments for "works on my machine" problems.

    pip install repodoctor-local
    repodoctor explain .

Why open source matters for this kind of tool: it reads other people's
repositories, so you should be able to check exactly what it does. It never
executes project code, never runs git in the scanned repo, keeps variable values
out of reports, and sends nothing over the network.

Ways to contribute:
- Starter tasks are open as `good first issue` (for example Yarn and pnpm
  lockfile support, more framework detection, macOS CI).
- Checks can be added as plugins through a small, versioned Python API, without
  changing the core.
- Experimental checks can start in "Labs", which never affects results or exit
  codes, and graduate later.

Honest limitations: Python and Node.js only, Linux-only CI, automatic repairs
are limited to two small config edits, and the VS Code extension isn't on the
Marketplace yet.

Built with Claude Code as an AI pair programmer; 300+ tests and CI on every change.

https://github.com/ElmehdiElkabia/repodoctor

Feedback on the code, docs, or contribution process is very welcome.
```

---

## r/coolgithubprojects

**Best angle:** visual and quick: one screenshot, one sentence, the install
command.
**Flair:** automatic language flair (Python).
**Rules to respect:** link to a GitHub repository; no reposts of the same
project for several months.

**Post type:** link post to the repository, or an image post with the link in
the first comment (check which the sidebar prefers).

**Title:**

```text
RepoDoctor: find out why a cloned Python/Node.js project won't run on your machine (versions, packages, env vars, ports, Docker)
```

**First comment (posted by you):**

```markdown
I built and maintain this. It reads the project's own files, checks your machine
against them, and gives a next step for each problem. It can also diff two
environments for "works on my machine" bugs, and never runs the project's code.

    pip install repodoctor-local
    repodoctor explain .

MIT-licensed, Python and Node.js projects for now. Built with an AI pair
programmer (Claude Code). Feedback welcome!
```

---

## r/devops (weekly self-promotion thread only)

**Best angle:** CI and environment drift: the JSON output, exit codes, PR
reports, Compose port conflicts.
**Flair:** none (a comment in the pinned weekly thread).
**Rules to respect:** no standalone promotional post; disclose affiliation at
the top; don't make promotion your only activity in the community.

**Comment:**

```markdown
Disclosure: I'm the author.

RepoDoctor checks a Python or Node.js repo against the machine it runs on:
runtimes, installed dependencies, env var names from .env.example (never values),
configured ports, Docker, and Compose data stores published beyond localhost.

CI angle: `repodoctor scan --json` exits 1 on errors, and `repodoctor pr`
compares a branch's scan with a saved base report and writes escaped Markdown
for the job summary. It never runs project code or git inside the repo.

pip install repodoctor-local · MIT · https://github.com/ElmehdiElkabia/repodoctor

Interested in what checks you'd want for onboarding or CI.
```
