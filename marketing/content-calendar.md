# 14-day content calendar

Dates assume a launch on **Monday, January 4, 2027**; shift them if you start
later. All times are **Morocco time (UTC+1)**. Morocco moves to UTC+0 during
Ramadan (expected around February 2027), so recheck times if the schedule
moves into that period.

Why these times:

- **LinkedIn, 08:30 to 09:30:** Moroccan and French recruiters and engineers
  start their day (France is also UTC+1 in winter).
- **Hacker News, Reddit, X, 14:00 to 16:00:** the US East Coast morning
  (08:00 to 10:00 Eastern), when those communities are most active, while
  Europe is still online.

## Before day 1 (December 29 to January 3)

Complete the [pre-launch checklist](launch-strategy.md#pre-launch-checklist-before-day-1):
About box and topics, social preview, deploy and check the demo, a screenshot in
the README, good first issues, Discussions, the video and GIFs, and a week of
genuine participation in the target subreddits.

## Schedule

| Day | Date | Platform | Content type | Time | Post | Visual | Call to action |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Mon Jan 4 | LinkedIn | Launch announcement | 09:00 | [linkedin.md §1](linkedin.md#1-product-launch-announcement) | `07-works-on-my-machine-compare.png` or the video | Try it on a real project and share what it gets wrong |
| 1 | Mon Jan 4 | X | Launch tweet | 15:00 | [x-thread.md §1](x-thread.md#1-short-launch-tweet) | `00-terminal-explain.png` | Install command and repository |
| 2 | Tue Jan 5 | Hacker News | Show HN | 14:30 | [hacker-news.md](hacker-news.md) (rewrite by hand) | None (link to repository) | Feedback on false positives and the security model |
| 2 | Tue Jan 5 | GitHub | Respond | All afternoon | Answer HN comments; turn good suggestions into issues | — | — |
| 3 | Wed Jan 6 | r/Python | Showcase | 15:00 | [reddit.md, r/Python](reddit.md#rpython) | `00-terminal-explain.png` inside the post | Feedback on checks and false positives |
| 3 | Wed Jan 6 | X | Technical thread | 16:00 | [x-thread.md §2](x-thread.md#2-technical-launch-thread-7-posts) | Video, 00, 07, 03, 02 | Read the thread, try it |
| 4 | Thu Jan 7 | LinkedIn | Engineering journey | 08:30 | [linkedin.md §2](linkedin.md#2-personal-engineering-journey) | Workspace photo or `00-terminal-explain.png` | PFE internship conversations |
| 4 | Thu Jan 7 | DEV Community | Long-form article | 14:00 | [dev-article.md](dev-article.md) | Images in the article | Comments and feedback |
| 5 | Fri Jan 8 | r/SideProject | Story post | 15:00 | [reddit.md, r/SideProject](reddit.md#rsideproject) | `07-works-on-my-machine-compare.png` | "What would make this useful for you?" |
| 6 | Sat Jan 9 | X | Feature post (snapshot diff) | 11:00 | [x-thread.md §3](x-thread.md#3-most-impressive-feature-snapshot-comparison) | GIF 1 or `07-works-on-my-machine-compare.png` | Try `snapshot` and `diff` |
| 6 | Sat Jan 9 | Hashnode | Cross-post of the article | 11:30 | dev-article.md, canonical URL set to DEV | Same as DEV | — |
| 7 | Sun Jan 10 | — | Rest and review | — | Read all feedback, fix the quickest real bug, release a patch if needed | — | — |
| 8 | Mon Jan 11 | LinkedIn | Architecture post | 09:00 | [linkedin.md §3](linkedin.md#3-technical-architecture-post) | `04-root-cause-affected-path.png` | "What would you check first?" |
| 8 | Mon Jan 11 | r/devops | Weekly self-promotion thread | When the thread is posted | [reddit.md, r/devops](reddit.md#rdevops-weekly-self-promotion-thread-only) | None | CI feedback |
| 9 | Tue Jan 12 | r/opensource | Promotional post | 15:00 | [reddit.md, r/opensource](reddit.md#ropensource) | None | Contributors for good first issues |
| 9 | Tue Jan 12 | Newsletters | Submissions | Any time | [launch-strategy.md, Newsletters](launch-strategy.md#newsletters) | — | — |
| 10 | Wed Jan 13 | X | Problem / solution post | 15:00 | [x-thread.md §4](x-thread.md#4-developer-problem--solution-post) | GIF 2 or `04-root-cause-affected-path.png` | Repository link |
| 10 | Wed Jan 13 | LinkedIn | Demo video | 18:00 | [linkedin.md §4](linkedin.md#4-short-demo-video-caption) | The 30-second video | Install command |
| 11 | Thu Jan 14 | r/coolgithubprojects | Link post | 15:00 | [reddit.md, r/coolgithubprojects](reddit.md#rcoolgithubprojects) | Repository link (social preview) | First comment with details |
| 11 | Thu Jan 14 | Discord | Showcase channels | Afternoon | [launch-strategy.md, Discord](launch-strategy.md#discord) | One screenshot | Conversation, not a link drop |
| 12 | Fri Jan 15 | X | Build-in-public update | 15:00 | [x-thread.md §5](x-thread.md#5-build-in-public-update) with real numbers only | A screenshot of a merged contribution or fixed issue | Thank people; say what's next |
| 13 | Sat Jan 16 | GitHub | Changelog and roadmap update | Any time | Publish what changed because of feedback; label new good first issues | — | — |
| 14 | Sun Jan 17 | LinkedIn | Recruiter post | 19:00 (scheduled for Mon 08:30 if possible) | [linkedin.md §5](linkedin.md#5-post-for-software-engineering-recruiters) | `03-root-cause.png` or carousel 00, 02, 04, 07 | Internship messages and shares |

Product Hunt is deliberately outside these two weeks; see
[product-hunt.md](product-hunt.md).

## Daily routine on launch days

1. Post at the planned time and stay online for two hours.
2. Reply to every comment. Be thankful for criticism; never argue.
3. Record each concrete suggestion as a GitHub issue and link it in your reply.
4. In the evening, note what worked: which post started real conversations,
   and which questions kept coming back (those belong in the README).

## Avoiding repetition

Each platform gets a different angle:

| Platform | Angle |
| --- | --- |
| LinkedIn | Your story, your learning, and your PFE search |
| X | Short, visual feature moments and lessons |
| Hacker News | The design and security model, written in your own words |
| r/Python | Python engineering, required showcase sections |
| r/SideProject | The relatable problem and the student journey |
| r/opensource | Contribution paths and transparency |
| r/devops | CI use and environment drift |
| DEV / Hashnode | The full technical write-up |

Never post the same text to two places, and never post to more than one
subreddit on the same day.
