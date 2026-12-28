import { isDependencyMap, type DependencyMap } from "./dependency-map";
import { isLabsReport, type LabsReport } from "./labs";
import { isOnboardingGuide, type OnboardingGuide } from "./onboarding";
import { isRootCauseAnalysis, type RootCauseAnalysis } from "./root-causes";
import { isRecord } from "./utils";

export type CheckStatus = "passed" | "failed" | "warning";

export type Finding = {
  severity: "error" | "warning";
  code: string;
  message: string;
  path: string;
  line: number | null;
  recommendation: string;
};

export type CheckResult = {
  id: string;
  title: string;
  status: CheckStatus;
  finding_indexes: number[];
};

export type Report = {
  root: string;
  projects: ("python" | "node")[];
  files_checked: number;
  findings: Finding[];
  checks: CheckResult[];
  dependency_map?: DependencyMap;
  root_causes?: RootCauseAnalysis;
  onboarding?: OnboardingGuide;
  labs?: LabsReport;
};

function isFinding(value: unknown): value is Finding {
  return (
    isRecord(value) &&
    (value.severity === "error" || value.severity === "warning") &&
    typeof value.code === "string" &&
    typeof value.message === "string" &&
    typeof value.path === "string" &&
    (value.line === null || Number.isInteger(value.line)) &&
    typeof value.recommendation === "string"
  );
}

export function isReport(value: unknown): value is Report {
  if (!isRecord(value)) return false;
  const { root, projects, files_checked, findings, checks, dependency_map } =
    value;
  return (
    typeof root === "string" &&
    Array.isArray(projects) &&
    projects.every((kind) => kind === "python" || kind === "node") &&
    typeof files_checked === "number" &&
    Number.isInteger(files_checked) &&
    files_checked >= 0 &&
    Array.isArray(findings) &&
    findings.every(isFinding) &&
    (dependency_map === undefined ||
      isDependencyMap(dependency_map, findings.length)) &&
    Array.isArray(checks) &&
    (value.onboarding === undefined ||
      isOnboardingGuide(value.onboarding, findings.length)) &&
    (value.labs === undefined || isLabsReport(value.labs, isFinding)) &&
    (value.root_causes === undefined ||
      isRootCauseAnalysis(
        value.root_causes,
        findings.length,
        dependency_map,
      )) &&
    checks.every(
      (check: unknown) =>
        isRecord(check) &&
        typeof check.id === "string" &&
        typeof check.title === "string" &&
        (check.status === "passed" ||
          check.status === "failed" ||
          check.status === "warning") &&
        Array.isArray(check.finding_indexes) &&
        check.finding_indexes.every(
          (index: unknown) =>
            typeof index === "number" &&
            Number.isInteger(index) &&
            index >= 0 &&
            index < findings.length,
        ),
    )
  );
}

export async function scan(): Promise<Report> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 30_000);
  try {
    const response = await fetch("/api/scan", {
      method: "POST",
      cache: "no-store",
      redirect: "error",
      signal: controller.signal,
    });
    if (response.status === 409) {
      throw new Error("A scan is already running. Try again shortly.");
    }
    if (!response.ok) {
      throw new Error(
        "The local scan failed. Check that RepoDoctor is running and the repository is accessible.",
      );
    }
    const report: unknown = await response.json();
    if (!isReport(report)) {
      throw new Error(
        "The local API returned an invalid or incompatible report.",
      );
    }
    return report;
  } catch (error) {
    if (controller.signal.aborted) {
      throw new Error(
        "The dashboard stopped waiting for the scan. Try a smaller repository directory.",
      );
    }
    if (error instanceof SyntaxError) {
      throw new Error("The local API did not return a JSON report.");
    }
    throw error;
  } finally {
    window.clearTimeout(timeout);
  }
}

export function downloadReport(report: Report) {
  const link = document.createElement("a");
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }),
  );
  link.href = url;
  link.download = "repodoctor-report.json";
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
