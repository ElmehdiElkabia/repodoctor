# Roadmap

## MVP

- [x] Detect Python and Node.js projects and check their local runtimes.
- [x] Diagnose missing dependencies, environment variables, ports, and Docker.
- [x] Provide CLI explanations and JSON exports.
- [x] Serve an interactive dashboard and API on localhost.
- [x] Verify the Python and dashboard builds in CI.

## Diagnostics

- [x] Feature 01 — Interactive Dependency Map with configuration discovery,
  verified and inferred relationships, health states, and diagnostic evidence.
- [x] Feature 02 — Root Cause Explorer with ranked evidence, cycle-safe
  cascade analysis, and dependency-map highlights.

## Planned

- Detect workspace packages and report findings by package in a single scan.
- Expand dependency checks to common lockfiles, Yarn Plug'n'Play, and pip
  requirement includes.
- Support Docker Desktop and rootless Docker endpoints explicitly.
- Validate the port and executable probes on Windows and macOS CI runners.
- Publish versioned distributions and document a release workflow.
