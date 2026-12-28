# Security policy

## Supported versions

Security fixes target the latest release line, currently 0.2.x (published on
PyPI as `repodoctor-local`), and the `main` branch. The unpublished 0.1.0
release candidate is not supported.

## Report a vulnerability

Use **Report a vulnerability** on the repository’s Security Advisories page
when the private reporting form is available. Include the affected version
or commit, the observed impact, and a concise description using synthetic
data wherever possible. Remove credentials, environment variable values, and
private project paths from any attachments.
[RepoDoctor Security Advisories](https://github.com/ElmehdiElkabia/repodoctor/security/advisories)

If the private form is unavailable, open an issue asking the maintainers
for a private contact channel. Keep the issue limited to the contact
request and share vulnerability details only after a private channel is
established.

Maintainers will triage reports as availability permits and coordinate
disclosure with the reporter when a fix is ready.

## Trust boundaries

RepoDoctor reads repository configuration and probes the local environment.
Run it with an interpreter, `PATH`, and dashboard build you trust. Its API is
designed for loopback on a trusted single-user machine. Reports omit environment
variable values and may include local paths, package names, and missing variable
names. Review exports before sharing them. The [architecture notes](docs/architecture.md#local-trust-boundaries)
describe the application boundary. The [full feature audit](docs/architecture.md#full-feature-audit)
reviews every presentation, and the [release audit](docs/architecture.md#first-release-audit)
records the pre-release verification.

Plugins are installed Python packages that run inside RepoDoctor with your
permissions whenever a project enables them. Install only plugins you trust,
and set `REPODOCTOR_NO_PLUGINS=1` to disable them on a machine.
