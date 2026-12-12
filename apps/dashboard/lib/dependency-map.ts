import { isRecord } from "./utils";

export const componentKinds = {
  project: "Project",
  frontend: "Frontend",
  backend: "Backend",
  docker: "Docker",
  service: "Service",
  database: "Database",
  cache: "Cache",
  port: "Port",
} as const;

export const componentStates = {
  healthy: "Healthy",
  warning: "Warning",
  failed: "Failed",
  unknown: "Unknown",
} as const;

export type ComponentKind = keyof typeof componentKinds;
export type ComponentState = keyof typeof componentStates;
export type Confidence = "verified" | "inferred";
const relationships = [
  "association",
  "dependency",
  "docker_host",
  "port_binding",
] as const;
export type Relationship = (typeof relationships)[number];
const relationshipSet: ReadonlySet<unknown> = new Set(relationships);

type Evidence = { path: string; description: string };

export type GraphNode = {
  id: string;
  label: string;
  kind: ComponentKind;
  evidence: Evidence;
  technology: string | null;
  state: ComponentState;
  check_ids: string[];
  finding_indexes: number[];
};

export type GraphEdge = {
  id: string;
  source: string;
  target: string;
  label: string;
  confidence: Confidence;
  relationship?: Relationship;
  evidence: Evidence;
};

export type DependencyMap = {
  nodes: GraphNode[];
  edges: GraphEdge[];
  truncated: boolean;
};

function evidence(value: unknown): value is Evidence {
  return (
    isRecord(value) &&
    typeof value.path === "string" &&
    typeof value.description === "string"
  );
}

export function isDependencyMap(
  value: unknown,
  findingCount: number,
): value is DependencyMap {
  if (
    !isRecord(value) ||
    !Array.isArray(value.nodes) ||
    !Array.isArray(value.edges) ||
    typeof value.truncated !== "boolean"
  ) {
    return false;
  }
  const nodeIds = new Set<string>();
  for (const node of value.nodes as unknown[]) {
    if (
      !isRecord(node) ||
      typeof node.id !== "string" ||
      nodeIds.has(node.id) ||
      typeof node.label !== "string" ||
      typeof node.kind !== "string" ||
      !Object.hasOwn(componentKinds, node.kind) ||
      typeof node.state !== "string" ||
      !Object.hasOwn(componentStates, node.state) ||
      !evidence(node.evidence) ||
      (node.technology !== null && typeof node.technology !== "string") ||
      !Array.isArray(node.check_ids) ||
      !node.check_ids.every((id: unknown) => typeof id === "string") ||
      !Array.isArray(node.finding_indexes) ||
      !node.finding_indexes.every(
        (index: unknown) =>
          typeof index === "number" &&
          Number.isInteger(index) &&
          index >= 0 &&
          index < findingCount,
      )
    )
      return false;
    nodeIds.add(node.id);
  }
  const edgeIds = new Set<string>();
  for (const edge of value.edges as unknown[]) {
    if (
      !isRecord(edge) ||
      typeof edge.id !== "string" ||
      edgeIds.has(edge.id) ||
      typeof edge.source !== "string" ||
      !nodeIds.has(edge.source) ||
      typeof edge.target !== "string" ||
      !nodeIds.has(edge.target) ||
      typeof edge.label !== "string" ||
      (edge.confidence !== "verified" && edge.confidence !== "inferred") ||
      (edge.relationship !== undefined &&
        !relationshipSet.has(edge.relationship)) ||
      !evidence(edge.evidence)
    )
      return false;
    edgeIds.add(edge.id);
  }
  return true;
}

export type GraphFilters = {
  query: string;
  kind: ComponentKind | "";
  state: ComponentState | "";
  confidence: Confidence | "";
};

export function filterDependencyMap(
  graph: DependencyMap,
  filters: GraphFilters,
) {
  const query = filters.query.trim().toLowerCase();
  const nodes = graph.nodes.filter(
    (node) =>
      (!filters.kind || node.kind === filters.kind) &&
      (!filters.state || node.state === filters.state) &&
      (!query ||
        [
          node.label,
          node.technology,
          node.evidence.path,
          componentKinds[node.kind],
        ].some((field) => field?.toLowerCase().includes(query))),
  );
  const ids = new Set(nodes.map(({ id }) => id));
  const edges = graph.edges.filter(
    (edge) =>
      ids.has(edge.source) &&
      ids.has(edge.target) &&
      (!filters.confidence || edge.confidence === filters.confidence),
  );
  return { nodes, edges };
}
