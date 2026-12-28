import "./install-fake";

import * as assert from "node:assert/strict";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
import { beforeEach, test } from "node:test";

import { activate, type RepoDoctorController } from "../src/extension";
import { fakeCli, type FakeCli } from "./fake-cli";
import * as vscode from "./vscode-fake";

const { state } = vscode;
let root: string;
let cli: FakeCli;

const report = {
  findings: [
    { severity: "error", code: "python-syntax", message: "Bad syntax", path: "src/app.py", line: 3, recommendation: "Fix the syntax." },
    { severity: "error", code: "docker-unavailable", message: "No Docker", path: ".", line: null, recommendation: "" },
    { severity: "warning", code: "escape", message: "Odd path", path: "../outside.txt", line: null, recommendation: "" },
  ],
};

function folder(fsPath: string, index = 0): vscode.WorkspaceFolder {
  return { uri: vscode.Uri.file(fsPath), name: path.basename(fsPath), index };
}

function start(): { controller: RepoDoctorController; collection: vscode.DiagnosticCollection } {
  const controller = activate({ subscriptions: [] } as never);
  return { controller, collection: state.collections[0]! };
}

async function settle(): Promise<void> {
  for (let attempt = 0; attempt < 100; attempt += 1) {
    await new Promise((resolve) => setTimeout(resolve, 20));
    if (!state.statusItems[0]?.text.includes("sync~spin")) return;
  }
}

beforeEach(() => {
  vscode.reset();
  root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "repodoctor-ws-")));
  cli = fakeCli();
  cli.respond(report, 1);
  state.folders = [folder(root)];
  state.settings.set("executable", { globalValue: cli.executable });
});

test("scans trusted folders on startup and shows diagnostics", async () => {
  const { collection } = start();
  await settle();

  assert.deepEqual(cli.calls()[0]?.args, ["scan", root, "--json"]);
  const file = collection.entries.get(`file://${path.join(root, "src", "app.py")}`)!;
  assert.equal(file.length, 1);
  assert.equal(file[0]!.severity, vscode.DiagnosticSeverity.Error);
  assert.equal(file[0]!.code, "python-syntax");
  assert.equal(file[0]!.source, "RepoDoctor");
  assert.equal(file[0]!.message, "Bad syntax\nFix the syntax.");
  assert.deepEqual([file[0]!.range.start.line, file[0]!.range.start.character], [2, 0]);
  // "." and paths outside the folder attach to the folder itself.
  const folderItems = collection.entries.get(`file://${root}`)!;
  assert.deepEqual(folderItems.map((item) => item.code), ["docker-unavailable", "escape"]);
  const status = state.statusItems[0]!;
  assert.equal(status.text, "$(error) RepoDoctor: 2 errors, 1 warning");
  assert.equal(status.visible, true);
  assert.equal(status.command, "repodoctor.scan");
});

test("ignores an executable chosen by workspace settings", async () => {
  state.settings.set("executable", {
    globalValue: cli.executable,
    workspaceValue: path.join(root, "evil"),
  });
  start();
  await settle();
  assert.equal(cli.calls().length, 1);
});

test("waits for workspace trust before scanning", async () => {
  state.trusted = false;
  start();
  await settle();
  assert.equal(cli.calls().length, 0);
  await state.commands.get("repodoctor.scan")!();
  assert.deepEqual(state.messages, [
    { level: "warning", text: "Trust this workspace to run RepoDoctor." },
  ]);
  state.trusted = true;
  vscode.fire("trust", undefined);
  await settle();
  assert.equal(cli.calls().length, 1);
});

test("respects scanOnStartup and rescans after saves", async () => {
  state.settings.set("scanOnStartup", { globalValue: false });
  start();
  await settle();
  assert.equal(cli.calls().length, 0);

  const saved = { uri: vscode.Uri.file(path.join(root, "pyproject.toml")) };
  vscode.fire("save", saved);
  vscode.fire("save", saved);
  vscode.fire("save", { uri: vscode.Uri.file("/elsewhere/file.py") });
  await new Promise((resolve) => setTimeout(resolve, 1_300));
  await settle();
  assert.equal(cli.calls().length, 1);
});

test("coalesces scans requested while one is running", async () => {
  state.settings.set("scanOnStartup", { globalValue: false });
  const { controller } = start();
  cli.delay(0.3);
  const first = controller.scan(state.folders[0] as never, false);
  void controller.scan(state.folders[0] as never, false);
  void controller.scan(state.folders[0] as never, false);
  await first;
  await new Promise((resolve) => setTimeout(resolve, 900));
  await settle();
  // The first request, then one follow-up for the two made during it.
  assert.equal(cli.calls().length, 2);
});

test("keeps previous diagnostics when a scan fails", async () => {
  const { collection } = start();
  await settle();
  cli.respond("", 2, "repodoctor: boom");
  await state.commands.get("repodoctor.scan")!();
  await settle();
  assert.equal(collection.entries.size, 2);
  assert.equal(state.statusItems[0]!.text, "$(warning) RepoDoctor: scan failed");
  assert.equal(state.statusItems[0]!.tooltip, "repodoctor: boom");
  assert.deepEqual(state.messages.at(-1), { level: "error", text: "RepoDoctor: repodoctor: boom" });

  cli.respond("not json", 0);
  await state.commands.get("repodoctor.scan")!();
  assert.match(state.messages.at(-1)!.text, /valid JSON/);
});

test("opens onboarding, previews repairs, and clears", async () => {
  const { collection } = start();
  await settle();

  cli.respond("# Onboarding\n");
  await state.commands.get("repodoctor.onboarding")!();
  assert.deepEqual(state.documents, [{ language: "markdown", content: "# Onboarding\n" }]);
  assert.deepEqual(cli.calls().at(-1)?.args, ["onboard", root, "--markdown"]);

  cli.respond("Repair plan\n", 1);
  await state.commands.get("repodoctor.repairs")!();
  const output = state.outputs[0]!;
  assert.ok(output.lines.includes("Repair plan"));
  assert.ok(output.lines.at(-1)!.includes("repodoctor fix --interactive"));
  assert.equal(output.shown, true);
  assert.deepEqual(cli.calls().at(-1)?.args, ["fix", root, "--dry-run"]);

  await state.commands.get("repodoctor.clear")!();
  assert.equal(collection.entries.size, 0);
  assert.equal(state.statusItems[0]!.visible, false);
});

test("picks a folder in multi-root workspaces and drops removed folders", async () => {
  const second = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "repodoctor-ws-")));
  state.folders = [folder(root), folder(second, 1)];
  const { collection } = start();
  await settle();
  assert.equal(cli.calls().length, 2);
  assert.equal(state.statusItems[0]!.text, "$(error) RepoDoctor: 4 errors, 2 warnings");

  state.pick = undefined;
  await state.commands.get("repodoctor.onboarding")!();
  assert.equal(state.documents.length, 0);

  const removed = state.folders[1]!;
  state.folders = [state.folders[0]!];
  vscode.fire("folders", { added: [], removed: [removed] });
  assert.ok(![...collection.entries.keys()].some((key) => key.startsWith(`file://${second}`)));
  assert.equal(state.statusItems[0]!.text, "$(error) RepoDoctor: 2 errors, 1 warning");
});

test(
  "reads real RepoDoctor output",
  { skip: process.env.REPODOCTOR_EXECUTABLE ? false : "set REPODOCTOR_EXECUTABLE" },
  async () => {
    const demo = path.resolve(__dirname, "../../../../examples/dependency-map");
    state.folders = [folder(demo)];
    state.settings.set("executable", { globalValue: process.env.REPODOCTOR_EXECUTABLE });
    state.settings.set("timeoutSeconds", { globalValue: 120 });
    const { collection } = start();
    await settle();
    const manifest = collection.entries.get(`file://${path.join(demo, "pyproject.toml")}`)!;
    assert.ok(manifest.some((item) => item.code === "missing-python-dependency"));
    assert.match(state.statusItems[0]!.text, /RepoDoctor: \d+ errors?/);
  },
);
