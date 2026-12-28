# RepoDoctor launch package

Ready-to-publish launch material for RepoDoctor 0.2.0. Nothing here has been
posted. Every post waits for the maintainer's review and approval.

## Files

| File | What it contains |
| --- | --- |
| [launch-day.md](launch-day.md) | Final X and LinkedIn launch posts, attachments, alt text, posting steps |
| [positioning.md](positioning.md) | Product audit, tagline, pitch, GitHub description, topics, visual identity |
| [launch-strategy.md](launch-strategy.md) | Goals, pre-launch checklist, platform priorities, Discord and newsletter copy, rules |
| [linkedin.md](linkedin.md) | Five LinkedIn posts |
| [x-thread.md](x-thread.md) | Launch tweet, technical thread, feature post, problem/solution post, build-in-public update |
| [reddit.md](reddit.md) | Community-by-community eligibility, rules, flair, and full posts |
| [hacker-news.md](hacker-news.md) | Show HN submission and first comment |
| [product-hunt.md](product-hunt.md) | Product Hunt listing, with a recommendation on timing |
| [dev-article.md](dev-article.md) | Long-form article for DEV Community and Hashnode |
| [demo-script.md](demo-script.md) | 30-second video script, recording setup, screenshot and GIF list |
| [content-calendar.md](content-calendar.md) | 14-day schedule in Morocco time |
| [assets/](assets/) | Screenshots, launch visuals, and a screen recording of the real product |

## Verified facts used in this package

Checked on December 28, 2026 against the repository, the published package,
and the CI runs. Re-check anything that may have changed before posting.

| Fact | Value | How it was checked |
| --- | --- | --- |
| Install command | `pip install repodoctor-local` (Python 3.11+) | Installed 0.2.0 from PyPI into a clean virtual environment |
| Repository | https://github.com/ElmehdiElkabia/repodoctor | GitHub API |
| PyPI | https://pypi.org/project/repodoctor-local/ | PyPI JSON API: 0.2.0, wheel and sdist |
| Release | https://github.com/ElmehdiElkabia/repodoctor/releases/tag/v0.2.0 | Wheel, sdist, and VS Code `.vsix` attached |
| License | MIT | GitHub API |
| Tests | 300 Pytest, 22 Playwright end-to-end (with axe-core accessibility checks), 16 VS Code extension tests | Local runs and CI on the merge commit |
| CI | Python 3.11 and 3.14 on Linux, dashboard build and e2e, extension tests, wheel smoke test | GitHub Actions on `main` |
| Size | About 8,000 lines of Python engine code, 4,700 lines of tests, 3,700 lines of dashboard TypeScript | `wc -l` on the source tree |
| First commit | December 8, 2026 | Git history |
| Stars at time of writing | 1 | GitHub API. Do not quote star, download, or user counts in posts. |

## Not ready yet

- **Public demo.** GitHub Pages is not enabled and the Public demo workflow
  has never run, so there is no demo URL yet. After deploying it (see the
  pre-launch checklist), the expected address is
  `https://elmehdielkabia.github.io/repodoctor/demo/`. Open it before using it in
  a post.
- **Video and GIFs.** The script is ready in [demo-script.md](demo-script.md);
  the recording is not.

## Screenshots

All images were captured from `repodoctor-local` 0.2.0 installed from PyPI,
scanning `examples/dependency-map` with a real process holding port 15432.
The comparison screenshot uses two real snapshots of the same project, one
from an environment with Flask installed and the variable set, one without.

| File | Shows |
| --- | --- |
| `00-terminal-explain.png` | `repodoctor explain` output in a terminal |
| `01-scan-results.png` | Dashboard summary after a scan |
| `02-dependency-map.png` | Interactive dependency map |
| `03-root-cause.png` | Root Cause Explorer: the port conflict hypothesis and its evidence |
| `04-root-cause-affected-path.png` | Affected components highlighted on the map |
| `05-repair-plan.png` | Smart Repair plan |
| `06-health-card.png` | Shareable health card |
| `07-works-on-my-machine-compare.png` | Snapshot comparison between two environments |
| `08-terminal-ui.png` | Terminal UI listing all seven findings |
| `09-dashboard-demo.mp4` | 24-second recording: scan, dependency map, root cause, affected path |
| `launch-visual-16x9.png` | Launch graphic for X, built from real screenshots |
| `launch-visual-4x5.png` | Launch graphic for LinkedIn, built from real screenshots |

## AI-assisted development

RepoDoctor was built with Claude Code, an AI coding assistant, and this launch
package was drafted with it too. The posts say so plainly. Edit the
disclosure lines to describe exactly how you worked before publishing, and
rewrite any post in your own words where a community requires human-written
text (Hacker News, r/programming, r/devops; see [reddit.md](reddit.md)).
