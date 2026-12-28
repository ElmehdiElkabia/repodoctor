// Create a stand-in `repodoctor` executable that records how it was run.
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";

export interface FakeCli {
  executable: string;
  log: string;
  calls(): { args: string[]; cwd: string }[];
  respond(output: unknown, exitCode?: number, stderr?: string): void;
  delay(seconds: number): void;
}

export function fakeCli(): FakeCli {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), "repodoctor-fake-"));
  const executable = path.join(directory, "repodoctor");
  const log = path.join(directory, "calls.jsonl");
  const response = path.join(directory, "response.json");
  fs.writeFileSync(
    executable,
    `#!${process.execPath}
const fs = require("node:fs");
fs.appendFileSync(${JSON.stringify(log)}, JSON.stringify({ args: process.argv.slice(2), cwd: process.cwd() }) + "\\n");
const response = JSON.parse(fs.readFileSync(${JSON.stringify(response)}, "utf8"));
setTimeout(() => {
  process.stdout.write(response.stdout);
  process.stderr.write(response.stderr);
  process.exitCode = response.exitCode;
}, response.delay * 1000);
`,
    { mode: 0o755 },
  );
  let current = { stdout: "", stderr: "", exitCode: 0, delay: 0 };
  const save = (): void => fs.writeFileSync(response, JSON.stringify(current));
  save();
  return {
    executable,
    log,
    calls() {
      if (!fs.existsSync(log)) return [];
      return fs
        .readFileSync(log, "utf8")
        .trim()
        .split("\n")
        .map((line) => JSON.parse(line) as { args: string[]; cwd: string });
    },
    respond(output, exitCode = 0, stderr = "") {
      current = {
        ...current,
        stdout: typeof output === "string" ? output : JSON.stringify(output),
        stderr,
        exitCode,
      };
      save();
    },
    delay(seconds) {
      current = { ...current, delay: seconds };
      save();
    },
  };
}
