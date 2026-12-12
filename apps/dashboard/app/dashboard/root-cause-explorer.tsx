"use client";

import { GitBranch, Network } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import type { Report } from "@/lib/report";
import type { RootCause } from "@/lib/root-causes";
import { cn } from "@/lib/utils";

function observation(cause: RootCause) {
  return cause.observation === "confirmed_failure"
    ? "Confirmed failure"
    : "Warning";
}

function CauseDetails({
  cause,
  report,
  onShowMap,
}: {
  cause: RootCause;
  report: Report;
  onShowMap: (cause: RootCause) => void;
}) {
  const nodes = new Map(
    report.dependency_map?.nodes.map((node) => [node.id, node]),
  );
  const edges = new Map(
    report.dependency_map?.edges.map((edge) => [edge.id, edge]),
  );
  const observed = new Set(cause.finding_indexes);
  return (
    <article
      aria-label="Hypothesis details"
      className="min-w-0 space-y-5 rounded-lg border border-border bg-background p-4 sm:p-5"
    >
      <header>
        <p
          className={cn(
            "text-xs font-medium",
            cause.observation === "confirmed_failure"
              ? "text-danger"
              : "text-caution",
          )}
        >
          {observation(cause)}
        </p>
        <h3 className="mt-1 text-lg font-semibold break-words">
          {cause.title}
        </h3>
        {cause.origin_component_ids.length > 0 && (
          <p className="mt-1 text-xs break-words text-muted-foreground">
            {cause.origin_component_ids
              .map((id) => nodes.get(id)?.label)
              .join(" · ")}
          </p>
        )}
        {cause.origin_component_ids.length > 0 && (
          <Button
            variant="outline"
            className="mt-3"
            onClick={() => onShowMap(cause)}
          >
            <Network aria-hidden />{" "}
            {cause.affected.length > 0
              ? "Show affected components"
              : "Show component on map"}
          </Button>
        )}
      </header>

      <div>
        <h4 className="text-sm font-semibold">Why this is suspected</h4>
        <p className="mt-1.5 text-sm leading-6 text-muted-foreground">
          {cause.explanation}
        </p>
      </div>
      <div>
        <h4 className="text-sm font-semibold">Observed evidence</h4>
        <ul className="mt-2 space-y-2">
          {cause.finding_indexes.slice(0, 10).map((index) => {
            const finding = report.findings[index];
            return (
              <li
                key={index}
                className="border-l border-border pl-3 text-sm leading-5"
              >
                <p className="break-words">{finding.message}</p>
                <code className="block text-xs break-all text-muted-foreground">
                  {finding.path}
                  {finding.line === null ? "" : `:${finding.line}`} ·{" "}
                  {finding.code}
                </code>
              </li>
            );
          })}
        </ul>
        {cause.finding_indexes.length > 10 && (
          <p className="mt-2 text-xs text-muted-foreground">
            All {cause.finding_indexes.length} findings are in the JSON report.
          </p>
        )}
      </div>
      {cause.next_steps.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold">Recommended next steps</h4>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm leading-6 text-muted-foreground">
            {cause.next_steps.slice(0, 10).map((step) => (
              <li key={step} className="break-words">
                {step}
              </li>
            ))}
          </ul>
        </div>
      )}
      {cause.affected.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold">Potential cascade</h4>
          <ul className="mt-2 divide-y divide-border rounded-lg border border-border">
            {cause.affected.map((impact) => {
              const node = nodes.get(impact.component_id);
              const downstream =
                node?.finding_indexes.filter(
                  (index) =>
                    !observed.has(index) &&
                    report.findings[index].severity === "error",
                ) ?? [];
              // Impact walks may go against the displayed dependency arrow.
              let current = impact.component_id;
              const chain = [node?.label];
              const path = [...impact.edge_ids]
                .reverse()
                .map((id) => {
                  const edge = edges.get(id);
                  if (edge) {
                    current =
                      edge.source === current ? edge.target : edge.source;
                    chain.push(nodes.get(current)?.label);
                  }
                  return edge;
                })
                .reverse();
              return (
                <li key={impact.component_id}>
                  <details>
                    <summary className="cursor-pointer px-3 py-2 text-sm break-words">
                      {node?.label}
                      <span
                        className={cn(
                          "ml-2 text-xs",
                          impact.confidence === "verified"
                            ? "text-primary"
                            : "text-caution",
                        )}
                      >
                        {impact.confidence === "verified"
                          ? "Declared path"
                          : "Includes inference"}
                      </span>
                    </summary>
                    <div className="space-y-2 px-3 pb-3 text-xs leading-5 text-muted-foreground">
                      <p className="break-words text-foreground">
                        {chain.reverse().join(" → ")}
                      </p>
                      <ul>
                        {path.map(
                          (edge) =>
                            edge && (
                              <li key={edge.id} className="break-words">
                                {edge.evidence.description} ·{" "}
                                <code>{edge.evidence.path}</code>
                              </li>
                            ),
                        )}
                      </ul>
                      {downstream.length > 0 && (
                        <p className="break-words">
                          Also observed here:{" "}
                          {downstream
                            .slice(0, 3)
                            .map((index) => report.findings[index].message)
                            .join(" · ")}
                        </p>
                      )}
                    </div>
                  </details>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </article>
  );
}

export function RootCauseExplorer({
  report,
  onShowMap,
}: {
  report: Report;
  onShowMap: (cause: RootCause) => void;
}) {
  const [selectedId, setSelectedId] = useState<string>();
  const analysis = report.root_causes;
  const selected =
    analysis?.hypotheses.find((cause) => cause.id === selectedId) ??
    analysis?.hypotheses[0];

  return (
    <section
      aria-labelledby="root-causes-heading"
      className="mt-8 rounded-xl border border-border bg-card p-4 sm:p-6"
    >
      <h2
        id="root-causes-heading"
        className="flex items-center gap-2 text-lg font-semibold"
      >
        <GitBranch size={19} aria-hidden className="text-primary" /> Root Cause
        Explorer
      </h2>
      <p className="mt-2 text-sm leading-6 text-muted-foreground">
        Review ranked hypotheses. A confirmed failure is a scan result.
        Downstream effects are possible.
      </p>
      {analysis?.truncated && (
        <p role="status" className="mt-3 text-sm text-caution">
          The scan or analysis reached its size limit. The list and paths may be
          incomplete.
        </p>
      )}
      {!analysis ? (
        <p className="mt-4 text-sm text-muted-foreground">
          Update the local RepoDoctor CLI and rescan to get root-cause analysis.
        </p>
      ) : !selected ? (
        <p className="mt-4 text-sm text-muted-foreground">
          The scan found no failures or unverified checks to investigate.
        </p>
      ) : (
        <div className="mt-4 grid min-w-0 gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <ol
            aria-label="Ranked hypotheses"
            className="min-w-0 max-h-[36rem] space-y-2 overflow-auto p-1"
          >
            {analysis.hypotheses.map((cause, index) => (
              <li key={cause.id}>
                <button
                  type="button"
                  aria-pressed={selected.id === cause.id}
                  onClick={() => setSelectedId(cause.id)}
                  className={cn(
                    "w-full rounded-lg border px-3 py-2.5 text-left text-sm break-words focus-visible:outline-2 focus-visible:outline-ring",
                    selected.id === cause.id
                      ? "border-primary/50 bg-muted"
                      : "border-border hover:bg-muted",
                  )}
                >
                  <span className="font-semibold">
                    {index + 1}. {cause.title}
                  </span>
                  <span className="mt-1 block text-xs text-muted-foreground">
                    {observation(cause)} · {cause.affected.length} potentially
                    affected
                  </span>
                </button>
              </li>
            ))}
          </ol>
          <CauseDetails
            key={selected.id}
            cause={selected}
            report={report}
            onShowMap={onShowMap}
          />
        </div>
      )}
    </section>
  );
}
