# Hacker News: Show HN

## Is it eligible?

Yes. Show HN is for something you made that people can try, and RepoDoctor
installs with one command and runs on any Python or Node.js project. It is
personal work, not a landing page or a sign-up form.

## Rules that matter

From the [Show HN guidelines](https://news.ycombinator.com/showhn.html) and the
[HN guidelines](https://news.ycombinator.com/newsguidelines.html):

- Title starts with "Show HN:", is plain and factual: no uppercase emphasis,
  exclamation marks, or superlatives.
- People must be able to try it without signing up. (`pip install` works.)
- Never ask anyone to upvote or comment, and don't share a direct link asking
  for votes. Voting rings are detected and penalized.
- Be present in the thread and answer questions, including critical ones,
  without getting defensive.
- Moderators have reportedly asked that Show HN text be written by hand, not
  generated or edited by an LLM. **Treat the text below as notes and write the
  final post yourself.** Keep the AI-assistance disclosure.

## Timing

Weekday mornings in the US, roughly 8:00 to 10:00 Eastern, which is **14:00 to
16:00 in Morocco** (UTC+1). Tuesday to Thursday are usually best. Plan to stay
online for the following four hours.

## Submission

**Title** (keep under 80 characters):

```text
Show HN: RepoDoctor – find out why a cloned repo won't run on your machine
```

**URL:** `https://github.com/ElmehdiElkabia/repodoctor`

Leave the text field empty when submitting a URL, then post the comment below
immediately as the first comment.

## First comment (notes to rewrite in your own words)

```text
Hi HN, I'm a software engineering student at 1337 (42 Network) in Morocco, and
this is RepoDoctor.

The problem: you clone a project, follow the README, and it doesn't start. The
cause is usually boring (wrong Python/Node version, a missing package, an env var
nobody documented, a port already in use, Docker not running) but finding it
takes a while, and "works on my machine" conversations take longer.

RepoDoctor reads the project's own files (pyproject.toml, package.json, .nvmrc,
.env.example, compose.yaml), checks the current machine against them, and prints
each mismatch with the file and a next step:

    pip install repodoctor-local
    repodoctor explain .

A few things that may be interesting:

- Snapshots: `repodoctor snapshot -o mine.json` on two machines, then
  `repodoctor diff`, explains the differences. Env var values are never stored,
  only present/missing.
- It builds a dependency map from manifests and the Compose file and ranks
  problems by what they could block (e.g. host port 15432 -> db -> api -> web).
  Declared and inferred links are labeled differently, and downstream effects are
  shown as possible, not confirmed.
- It treats the scanned repo as untrusted. It never executes project code (syntax
  is compiled in memory), and it never runs git inside the repo, because repository
  config such as core.fsmonitor can make git execute programs. HEAD, refs,
  packed-refs and the index are parsed directly.
- The local dashboard API binds to 127.0.0.1, checks Host and Origin, and doesn't
  accept scan paths from the browser.
- An experimental check reproduces the rule `npm ci` uses for package.json /
  lockfile drift. I verified it against real npm in 12 scenarios and compared the
  semver matching with node-semver on ~1.17M random range/version pairs.

Limitations: Python and Node.js only, CI on Linux only, automatic repairs are
limited to two small config edits (everything else is guidance), and the Python
dependency check uses the interpreter it runs in.

Disclosure: I built it with Claude Code as a pair programmer. I set the design
constraints, reviewed the changes, and relied on the test suite (300 Python
tests, browser tests with accessibility checks) to keep claims honest.

I'd really value feedback on false positives, missing checks, and whether the
security model holds up.
```

## Replies to prepare

Have short, honest answers ready for questions that are likely to come up:

- **"Why not just use Dev Containers / Nix?"** They are better at preventing
  drift when a project adopts them. RepoDoctor is for projects as they are,
  including ones you don't control, and it can sit next to those tools.
- **"Why is the package called repodoctor-local?"** PyPI normalizes names, and
  `repodoctor` collides with an unrelated existing project, `repo-doctor`.
- **"How much was written by AI?"** Answer truthfully and specifically about
  your process.
- **"Does it send data anywhere?"** No. Scans run locally; the dashboard is on
  127.0.0.1; health cards contain only aggregate counts.
- **"Windows/macOS?"** Not covered by CI yet; reports welcome.
