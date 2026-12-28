# RepoDoctor for VS Code

Shows [RepoDoctor](https://github.com/ElmehdiElkabia/repodoctor) setup
diagnostics in the Problems panel. The extension runs the RepoDoctor CLI you
have installed, so results match `repodoctor scan` and no second engine is
bundled.

## Requirements

Install RepoDoctor so that `repodoctor` is on your `PATH`, or set
`repodoctor.executable` in your **user** settings to its full path, such as
`/home/me/.venvs/tools/bin/repodoctor`.

## Features

- Scans each workspace folder when VS Code starts and again after you save a
  file in it, then lists findings in the Problems panel at their file and
  line. Findings about the whole project appear on the folder.
- Shows the error and warning count in the status bar. Select it to rescan.
- **RepoDoctor: Show Onboarding Guide** opens the setup checklist as
  Markdown.
- **RepoDoctor: Preview Repairs** writes the repair plan to the RepoDoctor
  output channel. Apply allowlisted edits in a terminal with
  `repodoctor fix --interactive`, which asks before changing files.
- **RepoDoctor: Scan Workspace** and **RepoDoctor: Clear Diagnostics**.

## Settings

| Setting | Default | Description |
| --- | --- | --- |
| `repodoctor.executable` | `repodoctor` | Path to the CLI. User settings only. |
| `repodoctor.scanOnStartup` | `true` | Scan when the extension starts. |
| `repodoctor.scanOnSave` | `true` | Rescan a folder one second after a save. |
| `repodoctor.timeoutSeconds` | `60` | Stop a command that runs longer. User settings only. |

## Security

- Scans run only in trusted workspaces. In Restricted Mode the extension
  waits until you trust the workspace.
- A workspace's `.vscode/settings.json` cannot change the executable or the
  timeout, so a cloned repository cannot choose what runs.
- Commands run without a shell, with fixed arguments, a timeout, and an
  output limit. They start in the system temporary directory, not in the
  workspace, so a program in the repository named like the executable is
  never picked up.
- Report paths that would leave the folder are attached to the folder
  instead of to another file.

## Development

```sh
npm ci --ignore-scripts
npm run typecheck
npm test
REPODOCTOR_EXECUTABLE="$(command -v repodoctor)" npm test
```

The tests run against a stand-in for the VS Code API and a fake CLI; the
last command also checks real RepoDoctor output. To try the extension, open
this folder in VS Code, run `npm run compile`, and start the
**Run Extension** debug target, or build a package with
`npx @vscode/vsce package`.
