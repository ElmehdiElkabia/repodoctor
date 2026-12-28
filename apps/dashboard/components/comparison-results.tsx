"use client";

import { useState } from "react";

import { cn } from "@/lib/utils";

const relevance = {
  impact: { label: "Potential impact", className: "text-danger" },
  review: { label: "Review", className: "text-caution" },
  context: { label: "Context", className: "text-muted-foreground" },
  same: { label: "Same", className: "text-muted-foreground" },
};

export type ComparisonRow = {
  category: string;
  name: string;
  baseline: string;
  candidate: string;
  relevance: keyof typeof relevance;
  explanation: string;
  action: string | null;
};

export function summarizeComparison(rows: ComparisonRow[]): string {
  const changed = rows.filter((row) => row.relevance !== "same");
  const impact = changed.filter((row) => row.relevance === "impact").length;
  return `${changed.length} ${changed.length === 1 ? "difference" : "differences"}, ${impact} with potential impact.`;
}

export function ComparisonResults({ rows, includeMatches = true }: {
  rows: ComparisonRow[];
  includeMatches?: boolean;
}) {
  const [showSame, setShowSame] = useState(false);
  const changed = rows.filter((row) => row.relevance !== "same");
  const visible = showSame ? rows : changed;
  return (
    <section aria-labelledby="differences-heading" className="mt-8 rounded-xl border border-border bg-card">
      <div className="flex flex-wrap items-center justify-between gap-3 p-4 sm:p-5">
        <div>
          <h2 id="differences-heading" className="font-semibold">Snapshot comparison</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {changed.length} {changed.length === 1 ? "difference" : "differences"} · {changed.filter((row) => row.relevance === "impact").length} with potential impact
          </p>
        </div>
        {includeMatches && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={showSame} onChange={(event) => setShowSame(event.target.checked)} className="accent-primary" />
            Show matching observations
          </label>
        )}
      </div>
      {visible?.length ? (
        <div className="overflow-x-auto" tabIndex={0} aria-label="Side-by-side snapshot results" role="region">
          <table className="w-full min-w-[40rem] table-fixed border-collapse text-left text-sm">
            <thead className="border-y border-border bg-muted/50">
              <tr>
                <th scope="col" className="w-[24%] p-3 sm:px-5">Observation</th>
                <th scope="col" className="w-[16%] p-3">Baseline</th>
                <th scope="col" className="w-[16%] p-3">Candidate</th>
                <th scope="col" className="p-3">Relevance and next step</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {visible.map((row) => (
                <tr key={JSON.stringify([row.category, row.name])} className="align-top wrap-anywhere">
                  <th scope="row" className="p-3 font-medium sm:px-5">
                    <span className="block text-xs font-normal text-muted-foreground">{row.category}</span>
                    {row.name}
                  </th>
                  <td className="p-3 font-mono text-xs">{row.baseline}</td>
                  <td className="p-3 font-mono text-xs">{row.candidate}</td>
                  <td className="p-3">
                    <p className={cn("font-medium", relevance[row.relevance].className)}>{relevance[row.relevance].label}</p>
                    <p className="mt-1 text-muted-foreground">{row.explanation}</p>
                    {row.action && <p className="mt-1">{row.action}</p>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="border-t border-border p-5 text-sm text-muted-foreground">The recorded observations match.</p>}
    </section>
  );
}
