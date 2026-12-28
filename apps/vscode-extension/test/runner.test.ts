import * as assert from "node:assert/strict";
import * as os from "node:os";
import { test } from "node:test";

import { RunError, runRepoDoctor } from "../src/runner";
import { fakeCli } from "./fake-cli";

test("runs with fixed arguments outside the workspace", async () => {
  const cli = fakeCli();
  cli.respond("hello");
  const output = await runRepoDoctor(["scan", "/work/project", "--json"], {
    executable: cli.executable,
    timeoutMs: 10_000,
  });
  assert.equal(output, "hello");
  const [call] = cli.calls();
  assert.deepEqual(call?.args, ["scan", "/work/project", "--json"]);
  assert.equal(call?.cwd, os.tmpdir());
});

test("treats exit status 1 as findings with errors", async () => {
  const cli = fakeCli();
  cli.respond('{"findings": []}', 1);
  assert.equal(
    await runRepoDoctor(["scan"], { executable: cli.executable, timeoutMs: 10_000 }),
    '{"findings": []}',
  );
});

test("reports failures without echoing output", async () => {
  const cli = fakeCli();
  cli.respond("secret output", 2, "noise\nrepodoctor: Path does not exist\n");
  await assert.rejects(
    runRepoDoctor(["scan"], { executable: cli.executable, timeoutMs: 10_000 }),
    (error: unknown) =>
      error instanceof RunError && error.message === "repodoctor: Path does not exist",
  );
  await assert.rejects(
    runRepoDoctor(["scan"], { executable: "/nonexistent/repodoctor", timeoutMs: 10_000 }),
    /Could not find "\/nonexistent\/repodoctor"/,
  );
  cli.delay(5);
  await assert.rejects(
    runRepoDoctor(["scan"], { executable: cli.executable, timeoutMs: 300 }),
    /took too long/,
  );
});
