// Run the installed RepoDoctor CLI with fixed arguments and no shell.

import { execFile } from "node:child_process";
import * as os from "node:os";

export const MAX_OUTPUT_BYTES = 32 * 1024 * 1024;

export class RunError extends Error {}

export interface RunOptions {
  executable: string;
  timeoutMs: number;
}

/**
 * Run `repodoctor <args>` and return standard output.
 *
 * The working directory is the system temporary directory rather than the
 * workspace, so a program named like the executable inside an untrusted
 * checkout is never picked up on platforms that search the current
 * directory. Exit status 1 means "findings with errors" and still returns
 * output; any other failure raises RunError without echoing that output.
 */
export function runRepoDoctor(args: readonly string[], options: RunOptions): Promise<string> {
  return new Promise((resolve, reject) => {
    execFile(
      options.executable,
      [...args],
      {
        cwd: os.tmpdir(),
        timeout: options.timeoutMs,
        maxBuffer: MAX_OUTPUT_BYTES,
        windowsHide: true,
        encoding: "utf8",
        env: { ...process.env, NO_COLOR: "1", PYTHONIOENCODING: "utf-8" },
      },
      (error, stdout, stderr) => {
        if (!error) {
          resolve(stdout);
          return;
        }
        // execFile reports an exit status as a number and spawn errors as
        // string codes on the same property.
        const failure = error as {
          code?: unknown;
          killed?: boolean;
          signal?: NodeJS.Signals | null;
        };
        if (failure.code === 1 && !failure.killed) {
          resolve(stdout);
        } else if (failure.code === "ENOENT") {
          reject(
            new RunError(
              `Could not find "${options.executable}". Install RepoDoctor or set repodoctor.executable in your user settings.`,
            ),
          );
        } else if (failure.killed || failure.signal) {
          reject(new RunError("RepoDoctor took too long and was stopped."));
        } else if (failure.code === "ERR_CHILD_PROCESS_STDIO_MAXBUFFER") {
          reject(new RunError("RepoDoctor returned more output than the extension accepts."));
        } else {
          const detail = stderr.trim().split("\n").at(-1)?.slice(0, 300) ?? "";
          reject(new RunError(detail || "RepoDoctor could not scan this folder."));
        }
      },
    );
  });
}
