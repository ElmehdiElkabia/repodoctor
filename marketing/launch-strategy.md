# Launch strategy

## Goals, in order

1. **Useful feedback** from developers who try it on their own projects.
2. **Real installs and first contributors.** Issues and pull requests count
   for more than stars.
3. **Engineering reputation.** Show how the tool was designed, tested, and
   released, not just that it exists.
4. **PFE internship conversations.** Make it easy for a recruiter to see
   what you built and to contact you.

Stars follow from the first three. Never ask for them directly in community
posts; a single "a star helps if you find it useful" is acceptable on your
own LinkedIn and X posts only.

## Principles

- Lead with the problem ("it works on my machine"), not the feature list.
- Every platform gets its own angle and its own text. No copy-pasted posts.
- Say "I built this" and "I maintain it" in every community post.
- Disclose AI-assisted development plainly.
- Quote only verified facts (see [README.md](README.md)). No user, star, or
  download numbers, no testimonials, no invented benchmarks.
- Answer every comment within a few hours on launch days. Thank people for
  criticism and turn good suggestions into GitHub issues, linking back.
- Never use alternate accounts, vote rings, or "please upvote" messages. HN
  and Reddit both penalize them.

## Pre-launch checklist (before day 1)

Do these first; several posts depend on them.

- [ ] **Repository About box:** add the description and topics from
      [positioning.md](positioning.md), and set the website to the demo or
      PyPI page.
- [ ] **Social preview image:** upload a 1280 × 640 image (see
      positioning.md).
- [ ] **Deploy the public demo:** *Settings → Pages → Source: GitHub
      Actions*, then run the **Public demo** workflow from the Actions tab.
      Open `https://elmehdielkabia.github.io/repodoctor/demo/` and click through
      every tab before linking it anywhere.
- [ ] **README:** add one screenshot near the top (`assets/04-root-cause-affected-path.png`
      or `assets/07-works-on-my-machine-compare.png`) and a link to the demo.
- [ ] **Issues ready for newcomers:** open three to five small, well-described
      issues labeled `good first issue` (ideas: Yarn lockfile support in
      `lockfile-sync`, a macOS CI runner, more framework identifiers in the
      dependency map, Windows path handling in the docs).
- [ ] **Enable GitHub Discussions** so questions do not have to be issues.
- [ ] **Record the 30-second video and two GIFs** ([demo-script.md](demo-script.md)).
- [ ] **Reddit accounts:** comment helpfully in the target communities for a
      week before posting, so your account is not new to them.
- [ ] **LinkedIn profile:** headline mentions "Software Engineering student
      at 1337 · Looking for a 6-month PFE internship", with RepoDoctor in the
      Featured section.
- [ ] **Re-run the verification table** in README.md.

## Platform priorities

Ranked by relevance to the goals and by what each platform's rules allow.
Rules were checked on December 28, 2026, mostly through third-party summaries
because Reddit could not be opened directly; read each community's sidebar
before posting.

| Priority | Platform | Why | Rule constraints |
| --- | --- | --- | --- |
| 1 | LinkedIn | Recruiters, the 1337 network, Moroccan and French companies | None beyond normal etiquette |
| 1 | Show HN | Best technical feedback; the tool can be tried with one command | Must be something people can try; personal work; no vote solicitation; moderators have asked for hand-written text |
| 2 | r/Python | Python CLI built and distributed on PyPI | Showcase flair, text post, three required sections |
| 2 | X | Developer reach, build-in-public | None |
| 2 | DEV Community / Hashnode | Long-form technical article, search traffic | Canonical URL when cross-posting |
| 3 | r/SideProject | Welcomes side projects | Avoid reposting the same project within a month |
| 3 | r/opensource | MIT-licensed project | "Promotional" flair; keep self-promotion a small share of your activity |
| 3 | r/coolgithubprojects | Repository must be on GitHub (it is) | Language flair is automatic |
| 3 | r/devops | Developer environments, CI, Compose | Weekly self-promotion thread only; disclose affiliation at the top |
| 4 | Newsletters | PyCoder's Weekly, Changelog News | Editors choose; submit once |
| 4 | Discord communities | Direct conversations | Only in channels made for sharing projects |
| 5 | Product Hunt | Wide audience but less technical | Launch later, once the demo and video exist |
| — | r/programming | **Do not post the project.** | "No product promotion / 'I made this' project posts", and LLM-written text is banned. Only a hand-written technical article could fit, later |
| — | r/selfhosted | **Not relevant.** | RepoDoctor is not self-hosted server software, and projects under three months old are limited to the New Project megathread |

## Discord

Post only in channels made for sharing projects (often called
`#showcase`, `#show-and-tell`, or `#projects`), and read each server's rules
first. Good fits: Python-focused servers, developer-tools servers, and the
1337 / 42 student community. Do not cross-post the same message to several
channels in one server.

**Message (adapt per server):**

```text
Hi! I'm a 1337 student and I built RepoDoctor, an open-source CLI that tells you
why a cloned Python or Node.js project won't run on your machine: wrong runtime,
missing packages, missing env vars (names only, never values), busy ports, or
Docker not running. It also compares two machines' snapshots for "works on my
machine" bugs.

pip install repodoctor-local
repodoctor explain .

https://github.com/ElmehdiElkabia/repodoctor

I'd really like to know if it finds something useful (or wrong) on one of your
projects. Built with Claude Code as an AI pair programmer.
```

## Newsletters

Submit once each, after the Show HN or DEV article, so editors have something
substantial to link.

| Newsletter | Where | Submit |
| --- | --- | --- |
| PyCoder's Weekly | https://pycoders.com/submit | The DEV article, or the repository |
| Changelog News | https://changelog.com/news/submit (sign-in required) | The repository |
| Other developer-tool newsletters | Check each site's submission page | Only where they accept open-source tools |

**Submission text:**

```text
RepoDoctor: a local-first CLI that explains why a cloned Python or Node.js project
won't run on your machine. It checks runtimes, dependencies, environment variable
names, ports, and Docker against the project's own files, compares two
environments for "works on my machine" bugs, and ranks root causes on a dependency
map. It never executes the scanned project's code and never runs git inside it.
MIT, pip install repodoctor-local.
https://github.com/ElmehdiElkabia/repodoctor
```

## Measuring results

Track weekly, privately, and only for your own learning:

- GitHub: stars, forks, issues and pull requests opened by others, traffic
  (*Insights → Traffic*), referring sites.
- PyPI: downloads from https://pypistats.org/packages/repodoctor-local
  (expect noise from mirrors and bots).
- Feedback: list every concrete suggestion, then act on the top three.
- Career: recruiter messages and interview requests.

Do not publish these numbers until they are real and worth sharing, and then
quote them exactly.

## Sources for community rules

- [r/programming rules summary](https://willitstay.com/r/programming), [r/programming promotion rules](https://www.redditgrowthdb.com/database/subreddits/programming)
- [r/Python posting rules summary](https://willitstay.com/r/python)
- [r/selfhosted self-promotion rules](https://leadsrover.io/subreddits/r/selfhosted), [r/selfhosted removal rules](https://willitstay.com/r/selfhosted)
- [r/devops self-promotion rules](https://oneup.today/tools/reddit-self-promotion-checker/devops), [r/devops rules and disclosure](https://reddiscout.com/subreddits/devops/)
- [r/SideProject rules](https://www.redditmaster.com/subreddit-rules/sideproject), [r/coolgithubprojects rules](https://www.threadotter.com/subreddit-rules/coolgithubprojects), [subreddit rules comparison](https://okara.ai/blog/subreddits-that-allow-self-promotion)
- [Show HN guidelines](https://news.ycombinator.com/showhn.html), [Hacker News guidelines](https://news.ycombinator.com/newsguidelines.html)
- [PyCoder's Weekly submissions](https://pycoders.com/submit), [Changelog News submissions](https://changelog.com/submit)

These are mostly third-party summaries and disagree in places. The sidebar
and pinned posts of each community are the authority.
