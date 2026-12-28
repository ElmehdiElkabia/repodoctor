import type { Finding } from "./report";
import { isRecord } from "./utils";

// Experimental results from RepoDoctor Labs. They are separate from the
// report's findings and checks and never count toward its status.
export type LabStatus = "passed" | "warning" | "failed" | "skipped";

export type ExperimentResult = {
  id: string;
  title: string;
  status: LabStatus;
  findings: Finding[];
  notes: string[];
};

export type LabsReport = {
  enabled: string[];
  experiments: ExperimentResult[];
  notices: string[];
};

const strings = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every((item) => typeof item === "string");

export function isLabsReport(
  value: unknown,
  isFinding: (finding: unknown) => finding is Finding,
): value is LabsReport {
  return (
    isRecord(value) &&
    strings(value.enabled) &&
    strings(value.notices) &&
    Array.isArray(value.experiments) &&
    value.experiments.every(
      (experiment: unknown) =>
        isRecord(experiment) &&
        typeof experiment.id === "string" &&
        typeof experiment.title === "string" &&
        ["passed", "warning", "failed", "skipped"].includes(String(experiment.status)) &&
        Array.isArray(experiment.findings) &&
        experiment.findings.every(isFinding) &&
        strings(experiment.notes),
    )
  );
}
