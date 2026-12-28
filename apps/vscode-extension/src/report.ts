// Validate `repodoctor scan --json` output without depending on VS Code.
//
// The report describes a repository the user may not trust, so every value
// is checked before it becomes a diagnostic, and finding paths must stay
// inside the scanned folder.

import * as path from "node:path";

export type Severity = "error" | "warning";

export interface ReportFinding {
  severity: Severity;
  code: string;
  message: string;
  path: string;
  line: number | null;
  recommendation: string;
}

export interface Report {
  findings: ReportFinding[];
}

export class ReportError extends Error {}

export const MAX_FINDINGS = 10_000;
const MAX_TEXT = 4_096;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function text(value: unknown, field: string): string {
  if (typeof value !== "string" || value.length > MAX_TEXT) {
    throw new ReportError(`Each finding needs a ${field} string.`);
  }
  return value;
}

function finding(value: unknown): ReportFinding {
  if (!isRecord(value)) throw new ReportError("Each finding must be an object.");
  const severity = value.severity;
  if (severity !== "error" && severity !== "warning") {
    throw new ReportError("Each finding needs an error or warning severity.");
  }
  const line = value.line ?? null;
  if (line !== null && !(Number.isSafeInteger(line) && (line as number) >= 1)) {
    throw new ReportError("Finding lines must be positive integers.");
  }
  return {
    severity,
    code: text(value.code, "code"),
    message: text(value.message, "message"),
    path: text(value.path, "path"),
    line: line as number | null,
    recommendation: text(value.recommendation ?? "", "recommendation"),
  };
}

export function parseReport(output: string): Report {
  let parsed: unknown;
  try {
    parsed = JSON.parse(output);
  } catch {
    throw new ReportError("RepoDoctor did not return valid JSON.");
  }
  if (!isRecord(parsed) || !Array.isArray(parsed.findings)) {
    throw new ReportError("RepoDoctor returned an unexpected report.");
  }
  if (parsed.findings.length > MAX_FINDINGS) {
    throw new ReportError(`The report has more than ${MAX_FINDINGS} findings.`);
  }
  return { findings: parsed.findings.map(finding) };
}

/**
 * Resolve a report path inside root, or return undefined.
 *
 * RepoDoctor reports slash-separated paths relative to the scanned folder,
 * with "." for the folder itself. Absolute paths and paths that leave the
 * folder are refused.
 */
export function resolveInside(root: string, relative: string): string | undefined {
  if (relative === "" || relative.includes("\0")) return undefined;
  const parts = relative.split("/");
  if (relative.startsWith("/") || /^[A-Za-z]:/.test(relative) || parts.includes("..")) {
    return undefined;
  }
  const resolved = path.resolve(root, ...parts);
  const base = path.resolve(root);
  if (resolved !== base && !resolved.startsWith(base + path.sep)) return undefined;
  return resolved;
}

export function summarize(findings: readonly ReportFinding[]): {
  errors: number;
  warnings: number;
} {
  const errors = findings.filter((item) => item.severity === "error").length;
  return { errors, warnings: findings.length - errors };
}

export function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}
