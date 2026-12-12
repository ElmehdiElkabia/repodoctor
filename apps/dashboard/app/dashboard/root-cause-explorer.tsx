"use client";

import { ArrowRight } from "lucide-react";
import { useState } from "react";

import { type Report, type RootCauseAnalysis } from "@/lib/report";
import { cn } from "@/lib/utils";

export function RootCauseExplorer({
  report,
  analysis,
}: {
  report: Report;
  analysis: RootCauseAnalysis;
}) {
  const [selected, setSelected] = useState(0);
  const hypothesis = analysis.hypotheses[selected];
  const checks = new Map(report.checks.map((check) => [check.id, check]));
  const connected = new Set(
    analysis.dependencies.flatMap(({ prerequisite, dependent }) => [prerequisite, dependent]),
  );
  const affected = new Set(hypothesis?.affected_check_ids);
  const title = (id: string) => checks.get(id)?.title ?? id;

  function node(id: string) {
    const highlight = hypothesis?.check_id === id ? "Suspected cause" : affected.has(id) ? "Potentially affected" : "";
    const status = checks.get(id)?.status;
    return (
      <span
        className={cn(
          "rounded-md border px-2.5 py-1.5 text-xs wrap-anywhere",
          highlight ? "border-caution bg-caution/10" : "border-border",
        )}
      >
        <span className="font-medium">{title(id)}</span>
        <span className="block capitalize text-muted-foreground">{status}</span>
        {highlight && <span className="block text-caution">{highlight}</span>}
      </span>
    );
  }

  return (
    <section aria-labelledby="root-causes-heading" className="mt-8 rounded-xl border border-border bg-card p-4 sm:p-6">
      <h2 id="root-causes-heading" className="text-base font-semibold">Root Cause Explorer</h2>
      {hypothesis ? (
        <div className="mt-4 grid min-w-0 gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <ol aria-label="Ranked hypotheses" className="space-y-2">
            {analysis.hypotheses.map((item, rank) => (
              <li key={item.check_id}>
                <button
                  type="button"
                  aria-pressed={selected === rank}
                  onClick={() => setSelected(rank)}
                  className={cn(
                    "w-full rounded-lg border px-3 py-2 text-left text-sm wrap-anywhere focus-visible:outline-2 focus-visible:outline-ring",
                    selected === rank ? "border-primary bg-primary/10" : "border-border hover:bg-muted",
                  )}
                >
                  <span className="block font-medium">{rank + 1}. {title(item.check_id)}</span>
                  <span className="text-xs text-muted-foreground">
                    {item.observation === "failed" ? "Confirmed check failure" : "Warning"}
                  </span>
                </button>
              </li>
            ))}
          </ol>
          <div aria-live="polite" className="rounded-lg border border-border bg-background p-4 text-sm wrap-anywhere">
            <h3 className="font-semibold">{title(hypothesis.check_id)}</h3>
            <p className="mt-1 leading-6 text-muted-foreground">{hypothesis.explanation}</p>
            <h4 className="mt-4 font-medium">Supporting evidence</h4>
            <ul className="mt-1 list-disc space-y-1 pl-5 text-muted-foreground">
              {hypothesis.evidence_indexes.map((index) => {
                const finding = report.findings[index];
                return (
                  <li key={index}>
                    {finding.message}{" "}
                    <span className="font-mono text-xs">
                      ({finding.path}{finding.line !== null ? `:${finding.line}` : ""})
                    </span>
                  </li>
                );
              })}
            </ul>
            {hypothesis.next_steps.length > 0 && (
              <>
                <h4 className="mt-4 font-medium">Recommended next steps</h4>
                <ol className="mt-1 list-decimal space-y-1 pl-5 text-muted-foreground">
                  {hypothesis.next_steps.map((step) => <li key={step}>{step}</li>)}
                </ol>
              </>
            )}
          </div>
        </div>
      ) : (
        <p className="mt-2 text-sm text-muted-foreground">All applicable checks passed.</p>
      )}
      <div className="mt-5 border-t border-border pt-4">
        <h3 className="text-sm font-medium">Dependency graph</h3>
        <p className="mt-1 text-xs text-muted-foreground">
          {connected.size ? "Arrows point from prerequisites to dependents." : "No dependency links between the checks in this scan."}
        </p>
        <ul className="mt-3 flex flex-wrap gap-2" aria-label="Dependency graph connections and independent checks">
          {analysis.dependencies.map(({ prerequisite, dependent }) => (
            <li key={JSON.stringify([prerequisite, dependent])} className="flex min-w-0 items-center gap-2">
              {node(prerequisite)}
              <ArrowRight size={16} aria-hidden className="shrink-0 text-muted-foreground" />
              <span className="sr-only">is a prerequisite for</span>
              {node(dependent)}
            </li>
          ))}
          {report.checks.filter(({ id }) => !connected.has(id)).map(({ id }) => (
            <li key={id} className="flex min-w-0">{node(id)}</li>
          ))}
        </ul>
      </div>
    </section>
  );
}
