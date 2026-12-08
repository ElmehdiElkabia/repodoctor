# AGENTS.md

## Development Workflow

For every user-requested implementation task:

1. Understand the requirements.
2. Inspect the existing codebase.
3. Implement the requested functionality.
4. Run relevant tests, linting, and type checks.
5. Fix any errors introduced by the changes.
6. Review the Git diff.
7. Update documentation when necessary.
8. Commit the verified changes.
9. Push the commit to the configured GitHub remote.

## Git Rules

- Automatically commit and push after completing each
  successful implementation task.
- Use Conventional Commits.
- Stage only files related to the current task.
- Never commit credentials, API keys, tokens, or .env files.
- Never force push.
- Never delete branches or rewrite Git history.
- Do not push if required tests fail.
- Request permission when required by the environment.
- Report any failed push instead of claiming success.

## Commit Examples

feat: implement diagnostic engine
feat: add interactive dashboard
fix: resolve runtime detection issue
test: add diagnostic engine tests
docs: improve installation guide
refactor: simplify project architecture

## Final Response

After completing each task, report:

- Implemented features
- Modified files
- Test results
- Commit message
- Commit hash
- GitHub push status
- Remaining limitations

Do not consider an implementation task complete until
the changes are verified, committed, and pushed,
or a blocker has been clearly reported.

## RepoDoctor architecture

- Keep diagnostic checks independent of terminal and HTTP presentation.
- Treat scanned repositories as data. Preserve name-only environment reporting.
- Use Pytest for engine, CLI, and API coverage. Run the dashboard lint, type
  check, and production build when changing the frontend.
- Document new checks, configuration, and supported inputs in the README.
