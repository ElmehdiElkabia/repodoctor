# LinkedIn

Five posts, published over two weeks (see [content-calendar.md](content-calendar.md)).
Put links in the post body; LinkedIn is fine with them. Keep hashtags to
three or four at the end. Before posting, edit the AI-assistance sentence so it
describes exactly how you worked.

---

## 1. Product launch announcement

**Visual:** `assets/07-works-on-my-machine-compare.png`, or the 30-second video.
**Alt text:** "RepoDoctor dashboard comparing two environment snapshots: Flask is installed in one and missing in the other, and an environment variable is present in one and missing in the other."

```text
"It works on my machine."

Every developer has said it or heard it. I got tired of spending the first hour on
a new project guessing why it wouldn't start, so I built a tool for it.

Today I'm releasing RepoDoctor 0.2.0, an open-source CLI that tells you why a
Python or Node.js project won't run on your machine.

You run one command in the project folder:

pip install repodoctor-local
repodoctor explain .

It reads the project's own files and checks your machine against them:
• Python and Node.js versions
• missing or wrong dependency versions
• environment variables from .env.example (names only, never values)
• ports already in use, and Docker not running
• secrets committed by mistake

Each problem comes with the file it came from and a next step.

The part I like most: you can export a snapshot of your environment, your
teammate exports theirs, and RepoDoctor shows exactly what is different between
the two machines. No more comparing versions over chat.

It also has a local dashboard with a dependency map and a "root cause" view that
shows how one problem (like a busy database port) can block the services that
depend on it.

A few rules I kept from day one: it never runs the project's code, it never runs
git inside the scanned repo, and nothing leaves your machine.

It's MIT-licensed and young (Python and Node.js only for now, tested on Linux).
I built it with Claude Code as an AI pair programmer and checked it with 300+
automated tests.

I'd love feedback from anyone who tries it on a real project, especially when it
gets something wrong.

GitHub: https://github.com/ElmehdiElkabia/repodoctor

#OpenSource #Python #DeveloperTools
```

---

## 2. Personal engineering journey

**Visual:** a photo of your workspace, or `assets/00-terminal-explain.png`.
**Alt text:** "Terminal output of repodoctor explain listing seven errors, each with a file and a recommended action."

```text
This December I started a side project at 1337. Today it's on PyPI.

The idea came from something that happens all the time at school and in group
projects: you clone a teammate's repository and it doesn't start. Wrong Node
version, a missing package, an environment variable nobody documented, a port
already taken. Finding the cause takes longer than the actual work.

So I built RepoDoctor, a CLI that checks your machine against what a project
declares and tells you what's missing.

What I learned along the way:

1. Security changes the design early. A tool that scans other people's
repositories must treat them as untrusted. RepoDoctor never runs the project's
code, and it doesn't even run git inside the repo, because a repo's git config
can make git execute programs. It reads the .git files directly instead.

2. "Correct" needs a reference. My first lockfile check compared text and was
wrong. I rewrote it after testing real npm ci in 12 scenarios, and then checked my
version-range matching against the official node-semver library on more than a
million cases.

3. Shipping is its own project. Packaging, a release workflow, trusted publishing
to PyPI, and fixing a test that only failed on GitHub's runners (they have Docker
running, my container didn't) took real time.

4. AI changes the speed, not the responsibility. I used Claude Code heavily as a
pair programmer. It made it possible to build this much in a few weeks, but I
still had to decide what to build, review every change, and make the tests prove
the claims.

The project: https://github.com/ElmehdiElkabia/repodoctor

I'm also looking for a 6-month Software Engineering PFE internship. If your team
works on developer tools, backend, or platform engineering, I'd be happy to talk.

#1337 #SoftwareEngineering #OpenSource
```

---

## 3. Technical architecture post

**Visual:** `assets/04-root-cause-affected-path.png`.
**Alt text:** "Dependency map with the path from occupied host port 15432 through db and api to web highlighted."

```text
How do you build a tool that inspects untrusted repositories safely?

Some design notes from RepoDoctor, my open-source environment diagnostics CLI:

One engine, six interfaces.
The checks produce a single typed report. The CLI, a terminal UI, a local web
dashboard, a VS Code extension, and an MCP server for AI coding agents all render
that same report. The checks never know how they will be displayed.

The scanned project is data, never code.
Python files are compiled in memory to check syntax, never imported. Version
probes run with fixed arguments, a timeout, an isolated working directory, and an
allowlisted environment. Git data is read straight from .git (HEAD, refs,
packed-refs, the index) instead of running git, because repository config can
make git run arbitrary programs.

Secrets stay out of reports.
For environment variables, RepoDoctor records only whether a name is present.
Snapshots that you share with a teammate follow a strict allowlisted schema.

The dashboard can't be pointed somewhere else.
The local API binds to 127.0.0.1, validates the Host and Origin headers, and never
accepts a scan path from the browser.

Facts and guesses are labeled differently.
The dependency map marks links declared in your files as "verified" and links it
inferred (for example from a database client library) as dashed. The root cause
view ranks problems by how many components they could block, shows the path
(port 15432 → db → api → web), and says clearly that downstream effects are
possible, not confirmed.

Stack: Python (Typer, Rich, FastAPI, Textual), Next.js + React Flow for the
dashboard, Playwright + axe-core for end-to-end and accessibility tests. 300
Python tests, 22 browser tests, and CI on Python 3.11 and 3.14.

Full architecture notes: https://github.com/ElmehdiElkabia/repodoctor/blob/main/docs/architecture.md

What would you check first in a tool like this?

#SoftwareArchitecture #Python #Security
```

---

## 4. Short demo video caption

**Visual:** the 30-second video from [demo-script.md](demo-script.md), with subtitles burned in (most people watch muted).

```text
30 seconds: from "it won't start" to the actual cause.

A project with a busy database port, missing packages, and Docker stopped.
RepoDoctor finds all of it, maps what depends on what, and shows which problem to
fix first.

pip install repodoctor-local
repodoctor explain .

Open source: https://github.com/ElmehdiElkabia/repodoctor

#DeveloperTools #OpenSource
```

---

## 5. Post for software engineering recruiters

**Visual:** `assets/03-root-cause.png`, or a short carousel of screenshots 00, 02, 04, 07.
**Alt text (single image):** "RepoDoctor Root Cause Explorer showing a confirmed port conflict, its evidence, a recommended next step, and the services it could affect."

```text
I'm looking for a 6-month Software Engineering PFE internship, starting
[month, year]. Here's what I can bring, shown through a project I shipped.

I'm a software engineering student at 1337 (42 Network) in Morocco. My latest
project is RepoDoctor, an open-source developer tool now published on PyPI:
https://github.com/ElmehdiElkabia/repodoctor

What it shows about how I work:
• Product thinking: it solves a real, daily problem ("it works on my machine")
and explains every finding with a next step.
• Backend and systems: a typed Python engine, a FastAPI API, subprocess probes
with timeouts and allowlists, and parsers for Git's on-disk files.
• Security by design: it never executes scanned code, keeps secret values out of
every report, and locks its local API to the machine.
• Frontend: a Next.js dashboard with an interactive dependency graph, tested for
WCAG 2.2 AA accessibility.
• Quality and delivery: 300+ automated tests, CI on GitHub Actions, and a release
pipeline that publishes to PyPI with trusted publishing.
• Working with AI tools: I built it with Claude Code as a pair programmer, which
taught me a lot about reviewing, testing, and owning code I didn't type myself.

I'm interested in backend, developer tools, platform, or DevOps teams, in Morocco,
France, or remote.

If you're hiring interns or know someone who is, I'd be grateful for a message or
a share.

#PFE #Internship #SoftwareEngineering #1337
```

Replace `[month, year]` with your real start date, and adjust the locations to the ones you want, before posting.
