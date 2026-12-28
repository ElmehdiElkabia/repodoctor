import type { HealthCard } from "@/app/dashboard/health-card-view";
import { isHealthCard } from "@/app/dashboard/health-card-view";
import type { RepairOverview } from "@/app/dashboard/repair-view";
import type { ComparisonRow } from "@/components/comparison-results";
import { isReport, type Report } from "@/lib/report";
import { isRecord } from "@/lib/utils";

// Sample data written by scripts/generate_demo_data.py from RepoDoctor's
// engine. The demo validates it with the same checks as live API responses.
export type DemoSample = {
  id: string;
  title: string;
  description: string;
  report: Report;
  repairs: RepairOverview;
  health: HealthCard;
};

export type DemoData = {
  repodoctor_version: string;
  captured_on: string;
  platform: { os: string; architecture: string };
  samples: DemoSample[];
  comparison: {
    example: string;
    baseline: string;
    candidate: string;
    rows: ComparisonRow[];
  };
};

const relevances = ["impact", "review", "context", "same"];

function isComparisonRow(value: unknown): value is ComparisonRow {
  return (
    isRecord(value) &&
    ["category", "name", "baseline", "candidate", "explanation"].every(
      (key) => typeof value[key] === "string",
    ) &&
    relevances.includes(String(value.relevance)) &&
    (value.action === null || typeof value.action === "string")
  );
}

function isRepairOverview(value: unknown, findings: number): value is RepairOverview {
  return (
    isRecord(value) &&
    Array.isArray(value.findings) &&
    Array.isArray(value.history) &&
    Array.isArray(value.actions) &&
    value.actions.every(
      (action: unknown) =>
        isRecord(action) &&
        typeof action.path === "string" &&
        typeof action.purpose === "string" &&
        (action.risk === "low" || action.risk === "requires-review") &&
        Array.isArray(action.prerequisites) &&
        Array.isArray(action.changes) &&
        (action.command === null || typeof action.command === "string") &&
        Array.isArray(action.finding_indexes) &&
        action.finding_indexes.every(
          (index: unknown) => Number.isInteger(index) && Number(index) < findings,
        ),
    )
  );
}

function isSample(value: unknown): value is DemoSample {
  return (
    isRecord(value) &&
    typeof value.id === "string" &&
    /^[a-z0-9-]+$/.test(value.id) &&
    typeof value.title === "string" &&
    typeof value.description === "string" &&
    isReport(value.report) &&
    isRepairOverview(value.repairs, value.report.findings.length) &&
    isHealthCard(value.health)
  );
}

export function parseDemoData(value: unknown): DemoData {
  if (
    !isRecord(value) ||
    value.schema_version !== 1 ||
    typeof value.repodoctor_version !== "string" ||
    typeof value.captured_on !== "string" ||
    !isRecord(value.platform) ||
    typeof value.platform.os !== "string" ||
    typeof value.platform.architecture !== "string" ||
    !Array.isArray(value.samples) ||
    value.samples.length === 0 ||
    !value.samples.every(isSample) ||
    !isRecord(value.comparison) ||
    typeof value.comparison.example !== "string" ||
    typeof value.comparison.baseline !== "string" ||
    typeof value.comparison.candidate !== "string" ||
    !Array.isArray(value.comparison.rows) ||
    !value.comparison.rows.every(isComparisonRow)
  ) {
    throw new Error("The demo sample data does not match the dashboard's report shape.");
  }
  return value as DemoData;
}
