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

export type Hypothesis = {
  check_id: string;
  observation: "failed" | "warning";
  explanation: string;
  affected_check_ids: string[];
  evidence_indexes: number[];
  next_steps: string[];
};

export type RootCauseAnalysis = {
  dependencies: { prerequisite: string; dependent: string }[];
  hypotheses: Hypothesis[];
};

export type Report = {
  root: string;
  projects: ("python" | "node")[];
  files_checked: number;
  findings: Finding[];
  checks: CheckResult[];
  root_cause_analysis?: RootCauseAnalysis;
};

export async function scan(): Promise<Report> {
  const response = await fetch("/api/scan", {
    method: "POST",
    cache: "no-store",
  });
  if (response.status === 409)
    throw new Error("A scan is already running. Try again shortly.");
  if (!response.ok)
    throw new Error(
      "The local scan failed. Check that RepoDoctor is running and the repository is accessible.",
    );
  const report: Report = await response.json();
  if (!Array.isArray(report.checks)) {
    throw new Error("Update the local RepoDoctor CLI to use this dashboard.");
  }
  return report;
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
