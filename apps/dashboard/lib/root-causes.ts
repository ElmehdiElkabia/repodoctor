import type { Confidence, DependencyMap } from "./dependency-map";
import { isRecord } from "./utils";

export type PotentialImpact = {
  component_id: string;
  edge_ids: string[];
  confidence: Confidence;
};

export type RootCause = {
  id: string;
  rule: string;
  title: string;
  observation: "confirmed_failure" | "warning";
  explanation: string;
  finding_indexes: number[];
  origin_component_ids: string[];
  affected: PotentialImpact[];
  next_steps: string[];
};

export type RootCauseAnalysis = {
  hypotheses: RootCause[];
  truncated: boolean;
};

export function isRootCauseAnalysis(
  value: unknown,
  findingCount: number,
  graph: DependencyMap | undefined,
): value is RootCauseAnalysis {
  if (
    !isRecord(value) ||
    typeof value.truncated !== "boolean" ||
    !Array.isArray(value.hypotheses)
  )
    return false;
  const nodes = new Set(graph?.nodes.map((node) => node.id));
  const edges = new Set(graph?.edges.map((edge) => edge.id));
  const ids = new Set<string>();
  for (const cause of value.hypotheses as unknown[]) {
    if (
      !isRecord(cause) ||
      typeof cause.id !== "string" ||
      ids.has(cause.id) ||
      typeof cause.rule !== "string" ||
      typeof cause.title !== "string" ||
      (cause.observation !== "confirmed_failure" &&
        cause.observation !== "warning") ||
      typeof cause.explanation !== "string" ||
      !Array.isArray(cause.finding_indexes) ||
      cause.finding_indexes.length === 0 ||
      !cause.finding_indexes.every(
        (index: unknown) =>
          typeof index === "number" &&
          Number.isInteger(index) &&
          index >= 0 &&
          index < findingCount,
      ) ||
      !Array.isArray(cause.origin_component_ids) ||
      !cause.origin_component_ids.every(
        (id: unknown) => typeof id === "string" && nodes.has(id),
      ) ||
      !Array.isArray(cause.next_steps) ||
      !cause.next_steps.every((step: unknown) => typeof step === "string") ||
      !Array.isArray(cause.affected) ||
      !cause.affected.every(
        (impact: unknown) =>
          isRecord(impact) &&
          typeof impact.component_id === "string" &&
          nodes.has(impact.component_id) &&
          (impact.confidence === "verified" ||
            impact.confidence === "inferred") &&
          Array.isArray(impact.edge_ids) &&
          impact.edge_ids.length > 0 &&
          impact.edge_ids.every(
            (id: unknown) => typeof id === "string" && edges.has(id),
          ),
      )
    )
      return false;
    ids.add(cause.id);
  }
  return true;
}
