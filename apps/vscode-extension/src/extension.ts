// Show RepoDoctor findings in the Problems panel.
//
// The extension runs the installed CLI on each workspace folder and turns
// its JSON report into diagnostics. It never runs a shell, and the
// executable comes only from user settings, so a workspace cannot choose
// what runs.

import * as vscode from "vscode";

import { parseReport, plural, resolveInside, summarize, type ReportFinding } from "./report";
import { runRepoDoctor, type RunOptions } from "./runner";

const SAVE_DELAY_MS = 1_000;

interface FolderState {
  errors: number;
  warnings: number;
  failed?: string;
  uris: vscode.Uri[];
}

function userSetting<T>(key: string, fallback: T): T {
  // Read only user (global) and default values even if a workspace sets one.
  const inspected = vscode.workspace.getConfiguration("repodoctor").inspect<T>(key);
  return inspected?.globalValue ?? inspected?.defaultValue ?? fallback;
}

export function runOptions(): RunOptions {
  const executable = userSetting("executable", "repodoctor").trim() || "repodoctor";
  const seconds = Math.min(Math.max(userSetting("timeoutSeconds", 60), 5), 600);
  return { executable, timeoutMs: seconds * 1000 };
}

export function toDiagnostic(finding: ReportFinding): vscode.Diagnostic {
  const line = finding.line === null ? 0 : finding.line - 1;
  const range = new vscode.Range(line, 0, line, finding.line === null ? 0 : Number.MAX_SAFE_INTEGER);
  const message = finding.recommendation
    ? `${finding.message}\n${finding.recommendation}`
    : finding.message;
  const diagnostic = new vscode.Diagnostic(
    range,
    message,
    finding.severity === "error"
      ? vscode.DiagnosticSeverity.Error
      : vscode.DiagnosticSeverity.Warning,
  );
  diagnostic.source = "RepoDoctor";
  diagnostic.code = finding.code;
  return diagnostic;
}

export class RepoDoctorController implements vscode.Disposable {
  readonly diagnostics = vscode.languages.createDiagnosticCollection("repodoctor");
  readonly output = vscode.window.createOutputChannel("RepoDoctor");
  readonly status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 10);
  readonly states = new Map<string, FolderState>();
  private readonly running = new Map<string, Promise<void>>();
  private readonly pending = new Set<string>();
  private readonly timers = new Map<string, ReturnType<typeof setTimeout>>();

  constructor() {
    this.status.command = "repodoctor.scan";
    this.status.name = "RepoDoctor";
  }

  dispose(): void {
    for (const timer of this.timers.values()) clearTimeout(timer);
    this.timers.clear();
    this.diagnostics.dispose();
    this.output.dispose();
    this.status.dispose();
  }

  private requireTrust(): boolean {
    if (vscode.workspace.isTrusted) return true;
    void vscode.window.showWarningMessage("Trust this workspace to run RepoDoctor.");
    return false;
  }

  async scanAll(manual = false): Promise<void> {
    if (manual && !this.requireTrust()) return;
    if (!vscode.workspace.isTrusted) return;
    const folders = vscode.workspace.workspaceFolders ?? [];
    if (manual && folders.length === 0) {
      void vscode.window.showInformationMessage("Open a folder to scan it with RepoDoctor.");
      return;
    }
    await Promise.all(folders.map((folder) => this.scan(folder, manual)));
  }

  scheduleScan(folder: vscode.WorkspaceFolder): void {
    const key = folder.uri.toString();
    const existing = this.timers.get(key);
    if (existing) clearTimeout(existing);
    this.timers.set(
      key,
      setTimeout(() => {
        this.timers.delete(key);
        void this.scan(folder, false);
      }, SAVE_DELAY_MS),
    );
  }

  /** Scan one folder; a request during a scan runs once more afterward. */
  scan(folder: vscode.WorkspaceFolder, manual: boolean): Promise<void> {
    const key = folder.uri.toString();
    const active = this.running.get(key);
    if (active) {
      this.pending.add(key);
      return active;
    }
    const task = this.runScan(folder, manual).finally(() => {
      this.running.delete(key);
      this.render();
      if (this.pending.delete(key)) void this.scan(folder, false);
    });
    this.running.set(key, task);
    this.render();
    return task;
  }

  private async runScan(folder: vscode.WorkspaceFolder, manual: boolean): Promise<void> {
    const key = folder.uri.toString();
    const previous = this.states.get(key);
    try {
      const stdout = await runRepoDoctor(["scan", folder.uri.fsPath, "--json"], runOptions());
      const report = parseReport(stdout);
      const grouped = new Map<string, { uri: vscode.Uri; items: vscode.Diagnostic[] }>();
      for (const finding of report.findings) {
        const resolved = resolveInside(folder.uri.fsPath, finding.path);
        const uri = resolved ? vscode.Uri.file(resolved) : folder.uri;
        const entry = grouped.get(uri.toString()) ?? { uri, items: [] };
        entry.items.push(toDiagnostic(finding));
        grouped.set(uri.toString(), entry);
      }
      for (const uri of previous?.uris ?? []) this.diagnostics.delete(uri);
      for (const { uri, items } of grouped.values()) this.diagnostics.set(uri, items);
      const counts = summarize(report.findings);
      this.states.set(key, { ...counts, uris: [...grouped.values()].map((entry) => entry.uri) });
      this.output.appendLine(
        `${new Date().toLocaleTimeString()} ${folder.name}: ${plural(counts.errors, "error")}, ${plural(counts.warnings, "warning")}`,
      );
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      this.states.set(key, {
        errors: previous?.errors ?? 0,
        warnings: previous?.warnings ?? 0,
        failed: message,
        uris: previous?.uris ?? [],
      });
      this.output.appendLine(`${new Date().toLocaleTimeString()} ${folder.name}: ${message}`);
      if (manual) void vscode.window.showErrorMessage(`RepoDoctor: ${message}`);
    }
  }

  clear(): void {
    this.diagnostics.clear();
    this.states.clear();
    this.render();
  }

  render(): void {
    const states = [...this.states.values()];
    if (this.running.size > 0) {
      this.status.text = "$(sync~spin) RepoDoctor";
      this.status.tooltip = "RepoDoctor is scanning";
    } else if (states.length === 0) {
      this.status.hide();
      return;
    } else if (states.some((state) => state.failed)) {
      this.status.text = "$(warning) RepoDoctor: scan failed";
      this.status.tooltip = states.find((state) => state.failed)?.failed ?? "";
    } else {
      const errors = states.reduce((total, state) => total + state.errors, 0);
      const warnings = states.reduce((total, state) => total + state.warnings, 0);
      this.status.text =
        errors || warnings
          ? `$(${errors ? "error" : "warning"}) RepoDoctor: ${plural(errors, "error")}, ${plural(warnings, "warning")}`
          : "$(check) RepoDoctor";
      this.status.tooltip = "Rescan with RepoDoctor";
    }
    this.status.show();
  }

  private async pickFolder(): Promise<vscode.WorkspaceFolder | undefined> {
    const folders = vscode.workspace.workspaceFolders ?? [];
    if (folders.length <= 1) return folders[0];
    return vscode.window.showWorkspaceFolderPick({ placeHolder: "Choose a folder" });
  }

  async showOnboarding(): Promise<void> {
    if (!this.requireTrust()) return;
    const folder = await this.pickFolder();
    if (!folder) return;
    try {
      const markdown = await runRepoDoctor(
        ["onboard", folder.uri.fsPath, "--markdown"],
        runOptions(),
      );
      const document = await vscode.workspace.openTextDocument({
        language: "markdown",
        content: markdown,
      });
      await vscode.window.showTextDocument(document, { preview: true });
    } catch (error) {
      void vscode.window.showErrorMessage(
        `RepoDoctor: ${error instanceof Error ? error.message : String(error)}`,
      );
    }
  }

  async previewRepairs(): Promise<void> {
    if (!this.requireTrust()) return;
    const folder = await this.pickFolder();
    if (!folder) return;
    try {
      const plan = await runRepoDoctor(["fix", folder.uri.fsPath, "--dry-run"], runOptions());
      this.output.appendLine(`Repair plan for ${folder.name} (preview only):`);
      this.output.appendLine(plan.trimEnd());
      this.output.appendLine(
        "Apply allowlisted edits in a terminal with: repodoctor fix --interactive",
      );
      this.output.show(true);
    } catch (error) {
      void vscode.window.showErrorMessage(
        `RepoDoctor: ${error instanceof Error ? error.message : String(error)}`,
      );
    }
  }
}

export function activate(context: vscode.ExtensionContext): RepoDoctorController {
  const controller = new RepoDoctorController();
  const setting = (key: string): boolean =>
    vscode.workspace.getConfiguration("repodoctor").get<boolean>(key, true);
  context.subscriptions.push(
    controller,
    vscode.commands.registerCommand("repodoctor.scan", () => controller.scanAll(true)),
    vscode.commands.registerCommand("repodoctor.onboarding", () => controller.showOnboarding()),
    vscode.commands.registerCommand("repodoctor.repairs", () => controller.previewRepairs()),
    vscode.commands.registerCommand("repodoctor.clear", () => controller.clear()),
    vscode.workspace.onDidSaveTextDocument((document) => {
      if (!vscode.workspace.isTrusted || !setting("scanOnSave")) return;
      const folder = vscode.workspace.getWorkspaceFolder(document.uri);
      if (folder) controller.scheduleScan(folder);
    }),
    vscode.workspace.onDidGrantWorkspaceTrust(() => {
      if (setting("scanOnStartup")) void controller.scanAll();
    }),
    vscode.workspace.onDidChangeWorkspaceFolders((event) => {
      for (const folder of event.removed) {
        const state = controller.states.get(folder.uri.toString());
        for (const uri of state?.uris ?? []) controller.diagnostics.delete(uri);
        controller.states.delete(folder.uri.toString());
      }
      if (vscode.workspace.isTrusted && setting("scanOnStartup")) {
        for (const folder of event.added) void controller.scan(folder, false);
      }
      controller.render();
    }),
  );
  if (vscode.workspace.isTrusted && setting("scanOnStartup")) void controller.scanAll();
  return controller;
}

export function deactivate(): void {
  // Disposables registered in activate clean up the controller.
}
