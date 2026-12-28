# X (Twitter)

Every post below fits in 280 characters (X counts each link as 23). Attach
the listed image or video; posts with media get far more attention. Add the demo
link only after the demo is deployed and checked.

---

## 1. Short launch tweet

**Media:** `assets/00-terminal-explain.png`

```text
"Works on my machine" is a bug report with no details.

I built RepoDoctor: one command tells you why a Python or Node.js project won't run
on YOUR machine. Versions, packages, env vars, ports, Docker.

pip install repodoctor-local

Open source: https://github.com/ElmehdiElkabia/repodoctor
```

---

## 2. Technical launch thread (7 posts)

**1/7** (media: the 30-second video, or `assets/04-root-cause-affected-path.png`)

```text
You clone a repo, follow the README, and it doesn't start.

I built an open-source tool that tells you why, without running the project's code.

RepoDoctor 0.2.0 is out. Here's how it works 🧵
```

**2/7** (media: `assets/00-terminal-explain.png`)

```text
It reads the project's own files (pyproject.toml, package.json, .nvmrc, .env.example,
compose.yaml) and checks your machine against them:

• Python/Node versions
• missing packages
• env var names (never values)
• busy ports
• Docker

Every finding gets a next step.
```

**3/7** (media: `assets/07-works-on-my-machine-compare.png`)

```text
The "works on my machine" part:

repodoctor snapshot -o mine.json

Your teammate does the same. Then:

repodoctor diff theirs.json mine.json

You get every difference between the two environments, explained. Variable values
never go in the file, only "present" or "missing".
```

**4/7** (media: `assets/03-root-cause.png`)

```text
Root causes, not just a list of errors.

It builds a dependency map from your manifests and Compose file, then ranks problems
by what they could block:

Host TCP 15432 → db → api → web

Confirmed failures and possible effects are labeled differently, so it never
overstates.
```

**5/7** (no media)

```text
Security rules I kept from day one:

• never execute the scanned project's code
• never run git in it (repo config can make git run programs), so .git files are
parsed directly
• the local dashboard API only listens on 127.0.0.1 and checks Host/Origin
```

**6/7** (media: `assets/02-dependency-map.png`)

```text
One engine, six interfaces: CLI, terminal UI, local dashboard, VS Code extension,
CI-friendly PR reports, and an MCP server so AI coding agents can ask "why won't
this run?"

300 Python tests, 22 browser tests, CI on Python 3.11 and 3.14.
```

**7/7**

```text
It's young: Python + Node.js only, tested on Linux. Built with Claude Code as my
pair programmer.

pip install repodoctor-local
repodoctor explain .

I'd love to hear what it gets right or wrong on your projects:
https://github.com/ElmehdiElkabia/repodoctor
```

---

## 3. Most impressive feature: snapshot comparison

**Media:** `assets/07-works-on-my-machine-compare.png`

```text
Next time a teammate says "it works for me", don't ask them for 10 version numbers.

repodoctor snapshot -o theirs.json   (on their machine)
repodoctor diff theirs.json mine.json

Every difference, with a next step. Env var values are never included.

https://github.com/ElmehdiElkabia/repodoctor
```

---

## 4. Developer problem / solution post

**Media:** `assets/04-root-cause-affected-path.png`

```text
Problem: your database can't bind its port because something already uses 15432.
So the API that needs the database fails, and so does the web app.

RepoDoctor shows the chain from your Compose file: port 15432 → db → api → web.

Fix the first link.
https://github.com/ElmehdiElkabia/repodoctor
```

---

## 5. Build-in-public update

Post on day 10 to 12 with **real** numbers and lessons from the launch. Template
(fill in only true values; leave out any line you can't back up):

```text
RepoDoctor, one week after launch:

• [N] issues opened by other people
• most requested: [feature]
• a bug I'd never have found alone: [bug]

Next: [the change you're making because of feedback].

Thanks for trying it. https://github.com/ElmehdiElkabia/repodoctor
```

If there is little activity yet, post a technical lesson instead:

```text
Lesson from building RepoDoctor:

A test passed locally and failed on GitHub Actions. GitHub's runners have Docker
running; my dev container didn't. So the expected number of findings changed.

If a test depends on the machine, compute the expectation. Don't hardcode it.
```

---

## Character check

All posts above were drafted to stay under 280 characters, counting each URL as
23. Paste each one into X's composer to confirm before scheduling; if a post goes
over, shorten the list items first.
