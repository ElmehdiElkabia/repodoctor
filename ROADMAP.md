# Roadmap

## MVP

- [x] Detect Python and Node.js projects and check their local runtimes.
- [x] Diagnose missing dependencies, environment variables, ports, and Docker.
- [x] Provide CLI explanations and JSON exports.
- [x] Serve an interactive dashboard and API on localhost.
- [x] Verify the Python and dashboard builds in CI.

## Planned

- Detect workspace packages and report findings by package in a single scan.
- Expand dependency checks to common lockfiles, Yarn Plug'n'Play, and pip
  requirement includes.
- Support Docker Desktop and rootless Docker endpoints explicitly.
- Validate the port and executable probes on Windows and macOS CI runners.
- Publish versioned distributions and document a release workflow.
