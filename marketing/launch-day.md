# Launch day: X and LinkedIn

Ready-to-post copy for the personal accounts of Elmehdi Elkabia. Nothing
here has been published. Post only after reading every line yourself, and
post each one once.

Every number below was checked against the repository on 2026-12-28:
version 0.2.0 on PyPI as `repodoctor-local`, MIT license, 300 Pytest tests,
22 Playwright tests, 16 VS Code extension tests. The visuals show the real
dashboard and terminal UI scanning `examples/dependency-map` with a real
listener on port 15432 and no Docker daemon.

## Attachments

| File | Use | What it shows |
| --- | --- | --- |
| [`assets/launch-visual-16x9.png`](assets/launch-visual-16x9.png) | X image (3200×1800) | Tagline, install command, Root Cause Explorer path, terminal UI |
| [`assets/launch-visual-4x5.png`](assets/launch-visual-4x5.png) | LinkedIn image 1 (2160×2700) | Same content in a portrait layout that fills the mobile feed |
| [`assets/09-dashboard-demo.mp4`](assets/09-dashboard-demo.mp4) | X video, or LinkedIn as a separate post later | 24-second screen recording: scan, dependency map, root cause, affected path. No audio |
| [`assets/02-dependency-map.png`](assets/02-dependency-map.png) | LinkedIn image 2 | Dependency map |
| [`assets/03-root-cause.png`](assets/03-root-cause.png) | LinkedIn image 3 | Root Cause Explorer hypothesis |
| [`assets/08-terminal-ui.png`](assets/08-terminal-ui.png) | LinkedIn image 4 | Terminal UI with all seven findings |

X allows either up to four images or one video in a post, not both. Use the
16:9 image for the main post. If you prefer motion, attach the MP4 instead.

Alt text for the launch visual:

> RepoDoctor launch graphic. Headline: "It works on my machine." Find out
> why it doesn't work on yours. A dependency map highlights the path from
> occupied host port 15432 through db and api to web. A terminal window
> lists seven failed checks, including missing flask and an occupied port.

## X post

272 of 280 characters, counting the link as 23 and each arrow as 2.

```text
"It works on my machine."

I built RepoDoctor to explain why a project won't run on yours.

It checks runtimes, dependencies, env vars, ports and Docker, then traces the root cause:
port 15432 taken → db → api → web

pip install repodoctor-local
https://github.com/ElmehdiElkabia/repodoctor
```

Reply to your own post right after it is live (259 characters). This keeps
the AI disclosure visible on the launch without crowding the main post:

```text
Free and open source (MIT). It never runs the scanned project's code, and it reports env var names, never values.

Built with AI-assisted development (Claude Code). I designed and reviewed every change, backed by 300 tests.

Feedback and contributors welcome.
```

## LinkedIn post

Replace `[month year]` with your internship start date before posting.

```text
"It works on my machine."

Every developer has heard it. You clone a project, follow the README, and it still fails. The cause is usually something small and invisible: a missing package, the wrong Node.js version, an environment variable nobody mentioned, or a port another app is already using.

So I built RepoDoctor, an open-source tool that checks a Python or Node.js project against your machine and explains what is missing and why.

What it does:
• Checks runtimes, declared dependencies, environment variable names, local ports, and Docker
• Draws a dependency map of the project's services, ports, and tools
• Ranks likely root causes and shows the path of impact, for example: port 15432 is taken → db → api → web
• Compares two machines' snapshots to explain "works for my teammate, not for me"

You can use it as a CLI, a terminal UI, a local web dashboard, a VS Code extension, or an MCP server for AI assistants. One Python engine produces the same report for all of them.

A few engineering decisions I care about:
• It never runs code from the repository it scans. It reads files and runs fixed, time-limited probes like `node --version`.
• It reports environment variable names and never their values, so reports are safe to share.
• The dashboard API only listens on 127.0.0.1 and rejects unexpected Host and Origin headers.
• Automatic fixes are limited to a short allowlist, need your approval, and keep a backup you can roll back.
• It is tested with 300 Python tests, 22 browser tests, and 16 VS Code extension tests in CI.

To be transparent: I built it with AI-assisted development using Claude Code. I made the design decisions, set the security rules it follows, and reviewed every change. It taught me a lot about where AI speeds up engineering and where careful review still matters.

About me: I'm a Software Engineering student at 1337 (42 Network) in Morocco, and I'm looking for a 6-month PFE internship starting [month year], in backend, developer tools, or platform engineering. If your team works on problems like this, I would be glad to talk.

Try it: pip install repodoctor-local
Code: https://github.com/ElmehdiElkabia/repodoctor

Feedback, issues, and contributions are very welcome.

#OpenSource #Python #DeveloperTools #1337 #42Network #Internship
```

## How to post by hand

X (x.com, signed in as your own account):

1. Check the profile picture and handle in the left sidebar.
2. Click **Post**, paste the X post, and attach `launch-visual-16x9.png`.
3. Click **+Alt** on the image and paste the alt text.
4. Post, open it, click **Reply**, paste the reply, and post.
5. Copy the post URL from the share menu (**Copy link**).

LinkedIn (linkedin.com, signed in as your own profile):

1. Check the name and photo at the top of the feed.
2. Click **Start a post**, paste the LinkedIn post, and fill in the start date.
3. Add the four images in the order in the table above. Add alt text to each.
4. Set visibility to **Anyone**, then **Post**.
5. Open the post from your profile's Activity, use **⋯ → Copy link to post**.

After both are live, pin the X post to your profile and add the LinkedIn
post to your profile's Featured section. Reply to every genuine comment,
and do not ask friends for coordinated likes.
