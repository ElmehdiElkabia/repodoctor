# Demo video and visuals

Everything in the script uses real, working functionality from
`repodoctor-local` 0.2.0. Nothing is mocked or edited after recording, except
cuts, zoom, and subtitles.

## 30-second script

Format: 1920 × 1080 for LinkedIn, X, and Product Hunt; export a 1080 × 1350 crop
for mobile feeds. Burn in subtitles; most viewers watch muted. Dark theme, large
terminal font (at least 20 pt).

| Time | Screen | Action | On-screen text / voice-over |
| --- | --- | --- | --- |
| 0:00–0:04 | Terminal in a freshly cloned project | Run `python app.py` and let it fail with `ModuleNotFoundError: No module named 'flask'` | "Cloned a project. It won't start." |
| 0:04–0:09 | Same terminal | `repodoctor explain .` and the findings table appears | "One command checks my machine against the project." |
| 0:09–0:14 | Same terminal, zoom on rows | Highlight `TCP port 15432 is occupied` and `Python dependency flask is missing` | "Missing packages. A busy port. Docker not running." |
| 0:14–0:19 | Browser: dashboard, Dependency map | `repodoctor dashboard .`, Run scan, open **Dependency map** | "It maps how the pieces depend on each other." |
| 0:19–0:25 | Root Cause Explorer | Select **TCP port 15432 is occupied**, expand `web`, click **Show affected components** | "And shows which problem to fix first: port 15432 → db → api → web." |
| 0:25–0:28 | Smart Repair or the recommended next step | Show the recommended action text | "Every finding comes with a next step." |
| 0:28–0:30 | GitHub repository page | Show the repository and the install command | "RepoDoctor. Open source. pip install repodoctor-local" |

## Recording setup (reproducible)

Use the dependency-map example from the repository; it is designed to fail
in a known way.

```sh
git clone https://github.com/ElmehdiElkabia/repodoctor.git
cd repodoctor
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'repodoctor-local[dashboard]'
```

In a second terminal, hold the demo database's host port to create a real port
conflict (stop it with Ctrl+C after recording):

```sh
python3 -c 'import socket, time; s = socket.socket(); s.bind(("127.0.0.1", 15432)); s.listen(); time.sleep(3600)'
```

Make sure Docker is stopped, then record:

```sh
cd examples/dependency-map
repodoctor explain .
repodoctor dashboard .
```

Open `http://127.0.0.1:8765/dashboard/`, click **Run scan**, then follow the
script. Expected findings: three missing Python packages, two missing Node.js
packages, the occupied port 15432, and Docker unavailable (if Docker is
running on your machine, that last finding will not appear; that's fine).

The opening shot is `python app.py` in `examples/dependency-map`, which fails
on the missing Flask import. That runs the example's own code; it is RepoDoctor
that never executes project code.

**Before recording:** set a short shell prompt, hide desktop notifications,
use a clean browser profile, and make sure no personal paths, usernames, or
tokens are visible.

## Screenshots

Already captured from the real product in [assets/](assets/):

| Use | File |
| --- | --- |
| Hero image, X launch, Product Hunt gallery | `07-works-on-my-machine-compare.png` |
| Technical posts, DEV cover | `04-root-cause-affected-path.png` |
| Quick "what it does" | `00-terminal-explain.png` |
| Architecture posts | `02-dependency-map.png` |
| Recruiter post | `03-root-cause.png` |
| Feature details | `01-scan-results.png`, `05-repair-plan.png`, `06-health-card.png` |

Still worth capturing: the terminal UI (`repodoctor tui`), the onboarding tab,
VS Code's Problems panel with RepoDoctor diagnostics, and the snapshot diff in
the terminal.

## GIFs (5 to 8 seconds, under 5 MB)

1. **"Works on my machine":** two terminal panes. Left: `repodoctor snapshot -o
   theirs.json`; right: `repodoctor snapshot -o mine.json`, then `repodoctor diff
   theirs.json mine.json`, showing the differences table. Create the difference
   with two virtual environments, one with Flask installed and the variable
   set, exactly as used for `07-works-on-my-machine-compare.png`.
2. **Root cause click-through:** in the dashboard, select the port hypothesis,
   then **Show affected components**, and the path lights up on the map.
3. **Scan in one command:** `repodoctor explain .` filling the screen.

Tools: [asciinema](https://asciinema.org/) with `agg` for terminal GIFs, and any
screen recorder for the browser. Keep the cursor slow and pause one second on
the result.

## Alt text

Every image posted needs a description. Examples:

- `00`: "Terminal output of repodoctor explain listing seven errors, each with
  the file it came from and a recommended action."
- `02`: "RepoDoctor dependency map showing frameworks, services, a database,
  a cache, and ports, connected by verified and inferred links."
- `04`: "Dependency map with the path from occupied host port 15432 through
  the database and API to the web service highlighted."
- `07`: "Comparison of two environment snapshots: Flask is installed in one
  and missing in the other, and a required environment variable is present in
  one and missing in the other."
