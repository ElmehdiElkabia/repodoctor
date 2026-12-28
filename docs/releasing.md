# Releasing RepoDoctor

Releases are published by `.github/workflows/release.yml` when a maintainer
pushes a version tag. The workflow checks that the tag matches every version
file, runs the tests, builds the wheel and source distribution with the
dashboard bundled, publishes to PyPI, and creates the GitHub release with the
wheel, source distribution, and VS Code extension package attached.

The Python distribution is named `repodoctor-local`. PyPI compares names
after removing `-`, `_`, and `.`, so `repodoctor` collides with the unrelated
`repo-doctor` project. The command and import name stay `repodoctor`.

## One-time setup

1. On PyPI, add a pending Trusted Publisher under
   **Your projects → Publishing**, with project name `repodoctor-local`,
   owner `ElmehdiElkabia`, repository `repodoctor`, workflow `release.yml`,
   and environment `pypi`. No API token is stored anywhere.
2. In the GitHub repository, create an environment named `pypi` under
   **Settings → Environments**, and add yourself as a required reviewer so
   every upload waits for your approval.
3. Optionally, restrict tag creation for `v*` with a tag ruleset so only
   maintainers can start a release.

## Release checklist

1. Update the version in `pyproject.toml`, `apps/vscode-extension/package.json`
   and `apps/dashboard/package.json` (with their lockfiles, for example
   `npm --prefix apps/dashboard version X.Y.Z --no-git-tag-version`).
2. Rename the changelog's `Unreleased` section to `## X.Y.Z` and write
   `docs/releases/X.Y.Z.md`, which becomes the GitHub release text. Add it
   to `MANIFEST.in`.
3. Regenerate the demo samples so they record the new version:
   `python apps/dashboard/scripts/generate_demo_data.py`.
4. Run the full checks from `CONTRIBUTING.md`; `tests/test_release.py`
   verifies the version files agree.
5. Merge to `main` and wait for CI to pass there.
6. Tag the merge commit and push the tag:

   ```sh
   git tag -a vX.Y.Z -m "RepoDoctor X.Y.Z"
   git push origin vX.Y.Z
   ```

7. Approve the `pypi` deployment when the workflow asks, then check the
   PyPI page and the GitHub release.

A version number can be published to PyPI only once. If the workflow fails
before the publish job, fix the problem, delete the tag, and push it again.
If it fails after publishing, release a new patch version instead.

## After a release

- Run the **Public demo** workflow so the hosted demo shows the new version.
- Start a new `## Unreleased` section in `CHANGELOG.md`.
