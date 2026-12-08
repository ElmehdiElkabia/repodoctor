# Demo projects

These deliberately misconfigured projects can be scanned after installing
RepoDoctor. Start in the RepoDoctor checkout. The demos use empty variable
templates and leave the target projects’ dependencies uninstalled.

## Python onboarding

```sh
repodoctor explain examples/python-onboarding
```

| Finding code | Why it appears |
| --- | --- |
| `python-version` | The sample requires Python below 3.11, while RepoDoctor runs on Python 3.11 or newer. |
| `missing-python-dependency` | Flask is absent from a fresh RepoDoctor environment. |
| `missing-env` | `REPODOCTOR_DEMO_DATABASE_URL` is unset and the sample has no local dotenv assignment. |

Use a fresh virtual environment for the documented result. If Flask or the
named variable is already present, the matching finding will be absent.
The sample source is valid Python and the source check should pass.

## Node.js onboarding

Run the example with Node.js 22 or newer on `PATH`.

```sh
repodoctor explain examples/node-onboarding
```

| Finding code | Why it appears |
| --- | --- |
| `node-version` | The manifest requires Node.js 20. Without Node.js on `PATH`, the report shows `node-unavailable`. |
| `missing-node-dependency` | The sample has no installed Express dependency under `node_modules`. |
| `missing-env` | `REPODOCTOR_DEMO_API_URL` is unset and the sample has no local dotenv assignment. |

To demonstrate an occupied port, run the following in a second terminal
while port 45678 is available. The server listens on loopback and serves
only the Node demo directory.

```sh
python -m http.server 45678 --bind 127.0.0.1 --directory examples/node-onboarding
```

Rerun the scan and look for `port-occupied`. Stop the demo server with
Ctrl+C. If another service already owns that port, the check already reports
a conflict. For a JSON report, run `repodoctor scan examples/node-onboarding --json`.
