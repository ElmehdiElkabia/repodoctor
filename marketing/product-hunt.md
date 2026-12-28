# Product Hunt

## Recommendation: launch later, not in the first two weeks

Product Hunt rewards polished visuals, a website people can open in one
click, and a community ready on launch day. RepoDoctor is a command-line
developer tool whose demo site isn't deployed yet. Launch here once:

- the public demo is live and checked (it lets visitors try the dashboard
  without installing anything),
- the 30-second video exists,
- the Show HN and Reddit feedback has produced at least one improvement you
  can mention.

A good target is three to six weeks after the first launch, possibly with the
next release. Product Hunt days start at 00:01 Pacific time, which is **09:01 in
Morocco** (UTC+1). Plan to be available all day.

## Listing

**Name:** RepoDoctor

**Tagline** (60 characters max):

```text
Find out why a cloned project won't run on your machine
```

**Topics:** Developer Tools, Open Source, GitHub, Productivity

**Links:** GitHub repository, the demo URL (once deployed), PyPI page.

**Pricing:** Free (open source, MIT).

**Description** (260 characters max):

```text
Open-source CLI and local dashboard that checks a Python or Node.js project against
your machine: runtimes, packages, env var names, ports, Docker. Compares two
environments for "works on my machine" bugs and ranks root causes. Never runs
project code.
```

**Gallery** (in this order, 1270 × 760 recommended):

1. The 30-second video ([demo-script.md](demo-script.md)).
2. `assets/07-works-on-my-machine-compare.png`, caption: "Compare two
   environments and see exactly what differs."
3. `assets/04-root-cause-affected-path.png`, caption: "See which problem to fix
   first, and what it could block."
4. `assets/00-terminal-explain.png`, caption: "One command, every mismatch,
   with a next step."
5. `assets/02-dependency-map.png`, caption: "A dependency map built from your
   manifests and Compose file."

**Maker's first comment:**

```text
Hi Product Hunt! I'm Elmehdi, a software engineering student at 1337 (42 Network)
in Morocco.

RepoDoctor started from a problem I kept hitting in group projects: you clone a
teammate's repo and it doesn't start, and nobody knows why. It's usually the wrong
runtime version, a missing package, an undocumented environment variable, a port
already in use, or Docker not running.

RepoDoctor reads the project's own files and checks your machine against them,
then explains each problem with a next step. You can also compare snapshots of two
machines to settle "works on my machine" for good.

A few principles: it runs locally, never executes the project's code, and never
stores environment variable values.

Try it:
pip install repodoctor-local
repodoctor explain .

It supports Python and Node.js projects today. I built it with Claude Code as an AI
pair programmer. I'd love your feedback, and I'm also looking for a 6-month
Software Engineering internship (PFE) if your team is hiring.
```

## Rules to keep

- Don't ask for upvotes; ask people to try it and comment.
- Don't create accounts for friends to upvote; Product Hunt detects and
  penalizes it.
- Reply to every comment on launch day.
