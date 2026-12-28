"use client";

import {
  Background,
  Controls,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import { Network, Search } from "lucide-react";
import { useMemo, useState } from "react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import {
  componentKinds,
  componentStates,
  filterDependencyMap,
  type ComponentKind,
  type ComponentState,
  type Confidence,
  type DependencyMap,
  type GraphFilters,
  type GraphNode,
} from "@/lib/dependency-map";
import type { Report } from "@/lib/report";
import type { RootCause } from "@/lib/root-causes";
import { cn } from "@/lib/utils";

import "@xyflow/react/dist/style.css";

const emptyFilters: GraphFilters = {
  query: "",
  kind: "",
  state: "",
  confidence: "",
};
const lanes: Record<ComponentKind, number> = {
  project: 0,
  docker: 0,
  frontend: 1,
  backend: 1,
  service: 2,
  database: 3,
  cache: 3,
  port: 4,
};
const stateColors: Record<ComponentState, string> = {
  healthy: "text-primary",
  failed: "text-danger",
  warning: "text-caution",
  unknown: "text-muted-foreground",
};
const controlStyle =
  "min-h-10 w-full min-w-0 rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground focus-visible:outline-2 focus-visible:outline-ring";
type FlowNode = Node<{ label: ReactNode }>;

function layout(nodes: GraphNode[]): FlowNode[] {
  const activeLanes = [...new Set(nodes.map((node) => lanes[node.kind]))].sort(
    (a, b) => a - b,
  );
  const rows = new Map<number, number>();
  return nodes.map((node) => {
    const lane = lanes[node.kind];
    const row = rows.get(lane) ?? 0;
    rows.set(lane, row + 1);
    return {
      id: node.id,
      position: { x: activeLanes.indexOf(lane) * 214, y: row * 86 },
      sourcePosition: Position.Right,
      targetPosition: Position.Left,
      style: { width: 172 },
      ariaLabel: `${node.label}, ${componentKinds[node.kind]}, ${componentStates[node.state]}`,
      data: {
        label: (
          <div className="text-left">
            <div className="truncate text-xs font-semibold" title={node.label}>
              {node.label}
            </div>
            <div className={cn("mt-1 text-[10px]", stateColors[node.state])}>
              {componentKinds[node.kind]} · {componentStates[node.state]}
            </div>
          </div>
        ),
      },
    };
  });
}

function GraphDetails({
  node,
  graph,
  report,
}: {
  node: GraphNode;
  graph: DependencyMap;
  report: Report;
}) {
  const relationships = graph.edges.filter(
    ({ source, target }) => source === node.id || target === node.id,
  );
  const labels = new Map(
    graph.nodes.map((component) => [component.id, component.label]),
  );
  const checks = report.checks.filter((check) =>
    node.check_ids.includes(check.id),
  );
  return (
    <div aria-live="polite" className="space-y-5">
      <div>
        <p className={cn("text-xs font-medium", stateColors[node.state])}>
          {componentKinds[node.kind]} · {componentStates[node.state]}
        </p>
        <h3 className="mt-1 text-lg font-semibold break-words">{node.label}</h3>
        {node.technology && (
          <p className="mt-1 text-xs text-muted-foreground">
            {node.technology}
          </p>
        )}
      </div>
      <div>
        <h4 className="text-xs font-semibold text-foreground">
          Discovery evidence
        </h4>
        <p className="mt-1 text-sm leading-5 text-muted-foreground">
          {node.evidence.description}
        </p>
        <code className="mt-1 block text-xs break-all text-muted-foreground">
          {node.evidence.path}
        </code>
      </div>
      <div>
        <h4 className="text-xs font-semibold">Diagnostic evidence</h4>
        {checks.length > 0 ? (
          <p className="mt-1 text-sm text-muted-foreground">
            {checks.map(({ title }) => title).join(", ")}
          </p>
        ) : (
          <p className="mt-1 text-sm text-muted-foreground">
            No runtime check applies to this component.
          </p>
        )}
        <ul className="mt-2 space-y-2">
          {node.finding_indexes.map((index) => {
            const finding = report.findings[index];
            return (
              <li
                key={index}
                className="border-l border-border pl-2 text-sm leading-5"
              >
                <p className="break-words">{finding.message}</p>
                <code className="mt-1 block text-xs break-all text-muted-foreground">
                  {finding.path}
                  {finding.line === null ? "" : `:${finding.line}`} ·{" "}
                  {finding.code}
                </code>
                <p className="mt-1 text-xs break-words text-muted-foreground">
                  {finding.recommendation}
                </p>
              </li>
            );
          })}
        </ul>
      </div>
      {relationships.length > 0 && (
        <div>
          <h4 className="text-xs font-semibold">Relationships</h4>
          <ul className="mt-2 space-y-3">
            {relationships.map((edge) => (
              <li key={edge.id} className="text-xs leading-5">
                <p className="break-words">
                  {labels.get(edge.source)} → {labels.get(edge.target)}
                </p>
                <p
                  className={
                    edge.confidence === "inferred"
                      ? "text-caution"
                      : "text-primary"
                  }
                >
                  {edge.label} · {edge.confidence}
                </p>
                <p className="break-words text-muted-foreground">
                  {edge.evidence.description}
                </p>
                <code className="break-all text-muted-foreground">
                  {edge.evidence.path}
                </code>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function Filter({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Record<string, string>;
  onChange: (value: string) => void;
}) {
  return (
    <label className="flex min-w-0 flex-col gap-1.5 text-xs text-muted-foreground">
      {label}
      <select
        className={controlStyle}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">All</option>
        {Object.entries(options).map(([key, name]) => (
          <option key={key} value={key}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}

function MapView({
  graph,
  report,
  highlightedCause,
}: {
  graph: DependencyMap;
  report: Report;
  highlightedCause?: RootCause;
}) {
  const [filters, setFilters] = useState<GraphFilters>(emptyFilters);
  const [selectedId, setSelectedId] = useState("");
  const visible = useMemo(
    () => filterDependencyMap(graph, filters),
    [graph, filters],
  );
  const selected = visible.nodes.find((node) => node.id === selectedId);
  const nodes = useMemo(() => {
    const origins = new Set(highlightedCause?.origin_component_ids);
    const affected = new Set(
      highlightedCause?.affected.map((impact) => impact.component_id),
    );
    return layout(visible.nodes).map((node) => {
      if (!highlightedCause) return node;
      const origin = origins.has(node.id);
      const impact = affected.has(node.id);
      if (!origin && !impact)
        return { ...node, style: { ...node.style, opacity: 0.48 } };
      const color = origin ? "#fbbf24" : "#7dd3fc";
      return {
        ...node,
        ariaLabel: `${node.ariaLabel}, ${origin ? "Hypothesis origin" : "Potentially affected"}`,
        style: {
          ...node.style,
          borderColor: color,
          boxShadow: `0 0 0 2px ${color}`,
        },
      };
    });
  }, [visible.nodes, highlightedCause]);
  const edges = useMemo((): Edge[] => {
    const traced = new Set(
      highlightedCause?.affected.flatMap((impact) => impact.edge_ids),
    );
    return visible.edges.map((edge) => {
      const highlighted = traced.has(edge.id);
      const color = highlighted
        ? "#7dd3fc"
        : edge.confidence === "verified"
          ? "#64bd9d"
          : "#d5aa67";
      return {
        id: edge.id,
        source: edge.source,
        target: edge.target,
        type: "smoothstep",
        ariaLabel: `${edge.label}, ${edge.confidence}${highlighted ? ", impact path" : ""}`,
        selectable: false,
        zIndex: highlighted ? 1 : 0,
        style: {
          stroke: color,
          strokeWidth: highlighted ? 2.5 : 1.5,
          strokeDasharray: edge.confidence === "inferred" ? "5 4" : undefined,
          opacity: highlightedCause && !highlighted ? 0.36 : 1,
        },
        markerEnd: { type: MarkerType.ArrowClosed, color },
      };
    });
  }, [visible.edges, highlightedCause]);

  return (
    <>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1fr]">
        <label className="flex min-w-0 flex-col gap-1.5 text-xs text-muted-foreground">
          Search components
          <span className="relative">
            <Search
              size={15}
              aria-hidden
              className="pointer-events-none absolute top-3 left-3"
            />
            <input
              type="search"
              className={cn(controlStyle, "pl-9")}
              placeholder="Name, technology, or source"
              value={filters.query}
              onChange={(event) =>
                setFilters({ ...filters, query: event.target.value })
              }
            />
          </span>
        </label>
        <Filter
          label="Component type"
          value={filters.kind}
          options={componentKinds}
          onChange={(value) =>
            setFilters({ ...filters, kind: value as ComponentKind | "" })
          }
        />
        <Filter
          label="Health state"
          value={filters.state}
          options={componentStates}
          onChange={(value) =>
            setFilters({ ...filters, state: value as ComponentState | "" })
          }
        />
        <Filter
          label="Relationship"
          value={filters.confidence}
          options={{ verified: "Verified", inferred: "Inferred" }}
          onChange={(value) =>
            setFilters({ ...filters, confidence: value as Confidence | "" })
          }
        />
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted-foreground">
        <p role="status">
          {visible.nodes.length} of {graph.nodes.length} components
        </p>
        <span className="inline-flex items-center gap-1.5">
          <span aria-hidden className="w-4 border-t-2 border-primary" />{" "}
          Verified declaration
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span
            aria-hidden
            className="w-4 border-t-2 border-dashed border-caution"
          />{" "}
          Inferred relationship
        </span>
      </div>
      {visible.nodes.length === 0 ? (
        <div className="mt-4 rounded-lg border border-border p-6 text-center text-sm text-muted-foreground">
          <p>No components match these filters.</p>
          <Button
            className="mt-3"
            variant="outline"
            onClick={() => setFilters(emptyFilters)}
          >
            Reset filters
          </Button>
        </div>
      ) : (
        <div className="mt-4 grid min-w-0 gap-4 lg:grid-cols-[minmax(0,1fr)_18rem]">
          <div
            role="group"
            aria-label="Dependency graph canvas"
            aria-describedby="dependency-map-keyboard-hint"
            className="h-92 min-w-0 overflow-hidden rounded-lg border border-border bg-background sm:h-120"
          >
            <ReactFlow
              key={nodes.map(({ id }) => id).join("|")}
              nodes={nodes.map((node) => ({
                ...node,
                selected: node.id === selected?.id,
              }))}
              edges={edges}
              onNodeClick={(_, node) => setSelectedId(node.id)}
              onNodesChange={(changes) => {
                // Enter or Space on a focused node selects it without a click.
                const chosen = changes.find(
                  (change) => change.type === "select" && change.selected,
                );
                if (chosen?.type === "select") setSelectedId(chosen.id);
              }}
              nodesDraggable={false}
              nodesConnectable={false}
              selectNodesOnDrag={false}
              minZoom={0.08}
              maxZoom={2}
              fitView
              fitViewOptions={{ padding: 0.14, maxZoom: 1.1 }}
              colorMode="dark"
            >
              <Background gap={20} />
              <Controls showInteractive={false} />
            </ReactFlow>
          </div>
          <aside
            aria-label="Component details"
            className="min-w-0 rounded-lg border border-border bg-background p-4"
          >
            <p id="dependency-map-keyboard-hint" className="sr-only">
              Press Tab to move between components and Enter to inspect one,
              or choose a component from the Inspect component list.
            </p>
            <label className="mb-4 flex flex-col gap-1.5 text-xs text-muted-foreground">
              Inspect component
              <select
                className={controlStyle}
                value={selected?.id ?? ""}
                onChange={(event) => setSelectedId(event.target.value)}
              >
                <option value="">Select a component</option>
                {visible.nodes.map((node) => (
                  <option key={node.id} value={node.id}>
                    {node.label} · {componentKinds[node.kind]}
                  </option>
                ))}
              </select>
            </label>
            {selected ? (
              <GraphDetails node={selected} graph={graph} report={report} />
            ) : (
              <p className="text-sm text-muted-foreground">
                Select a node or use the list to see its checks and
                relationships.
              </p>
            )}
          </aside>
        </div>
      )}
    </>
  );
}

export function DependencyMapView({
  report,
  highlightedCause,
  onClearHighlight,
}: {
  report: Report;
  highlightedCause?: RootCause;
  onClearHighlight: () => void;
}) {
  const graph = report.dependency_map;
  const scanIssues =
    report.checks.find((check) => check.id === "dependency-map")
      ?.finding_indexes ?? [];
  return (
    <section
      aria-labelledby="dependency-map-heading"
      className="mt-8 rounded-xl border border-border bg-card p-4 sm:p-6"
    >
      <h2
        id="dependency-map-heading"
        className="mb-4 flex items-center gap-2 text-lg font-semibold"
      >
        <Network size={19} aria-hidden className="text-primary" /> Dependency
        map
      </h2>
      {highlightedCause && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-background p-3">
          <div>
            <p className="text-sm font-medium break-words">
              {highlightedCause.title}
            </p>
            <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs">
              <span className="text-caution">Hypothesis origin</span>
              <span className="text-sky-300">Potential impact path</span>
            </p>
          </div>
          <Button variant="outline" onClick={onClearHighlight}>
            Clear highlights
          </Button>
        </div>
      )}
      {scanIssues.map((index) => (
        <p role="status" key={index} className="mb-4 text-sm text-caution">
          {report.findings[index].message} · {report.findings[index].path}
        </p>
      ))}
      {graph?.truncated && (
        <p role="status" className="mb-4 text-sm text-caution">
          The map reached its size limit and shows a subset of the declarations.
        </p>
      )}
      {!graph ? (
        <p className="text-sm text-muted-foreground">
          This scan has no map data. Update the local RepoDoctor CLI and run a
          new scan.
        </p>
      ) : graph.nodes.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No supported components were found in this scan.
        </p>
      ) : (
        <MapView
          graph={graph}
          report={report}
          highlightedCause={highlightedCause}
        />
      )}
    </section>
  );
}
