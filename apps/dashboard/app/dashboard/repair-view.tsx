"use client";

import { useState } from "react";

import { CommandBlock } from "@/components/copy-button";
import { LiveStatus } from "@/components/live-status";
import { Button } from "@/components/ui/button";
import { type Finding } from "@/lib/report";

type Change = { line: number; before: string; after: string };

type RepairAction = {
  path: string;
  purpose: string;
  risk: "low" | "requires-review";
  prerequisites: string[];
  finding_indexes: number[];
  command: string | null;
  changes: Change[];
};

type RepairRun = {
  id: string;
  timestamp: string;
  operation: "apply" | "rollback";
  path: string;
  status: "pending" | "applied" | "rolled-back" | "failed";
  message: string;
  errors: number | null;
  warnings: number | null;
};

export type RepairOverview = {
  findings: Finding[];
  actions: RepairAction[];
  history: RepairRun[];
};

function ChangePreview({ changes }: { changes: Change[] }) {
  return (
    <ul aria-label="File change preview" className="mt-3 space-y-2">
      {changes.map(({ line, before, after }) => (
        <li key={line} className="rounded-md border border-border bg-background p-2">
          <span className="text-xs text-muted-foreground">Line {line}</span>
          <code className="block text-xs break-all text-danger">- {before}</code>
          <code className="block text-xs break-all text-primary">+ {after}</code>
        </li>
      ))}
    </ul>
  );
}

export function RepairView({ root, preset }: { root: string; preset?: RepairOverview }) {
  const [overview, setOverview] = useState<RepairOverview | undefined>(preset);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function refresh() {
    setLoading(true);
    setError("");
    try {
      const response = await fetch("/api/repairs", { method: "POST", cache: "no-store" });
      if (response.status === 409) throw new Error("A scan is already running. Try again shortly.");
      if (!response.ok) throw new Error("The local repair plan or history could not be loaded.");
      setOverview(await response.json());
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not load repair results.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section aria-labelledby="repairs-heading" className="mt-8 rounded-xl border border-border bg-card p-4 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="repairs-heading" className="text-base font-semibold">Smart Repair</h2>
        {!preset && (
          <Button variant="outline" disabled={loading} onClick={refresh}>
            {loading ? "Checking…" : overview ? "Refresh repairs" : "Load repair plan"}
          </Button>
        )}
      </div>
      <LiveStatus
        message={
          loading
            ? "Loading the repair plan…"
            : overview
              ? `Repair plan loaded: ${overview.actions.length} ${overview.actions.length === 1 ? "action" : "actions"}.`
              : ""
        }
      />
      {error && <p role="alert" className="mt-2 text-sm text-danger">{error}</p>}
      {overview && (
        <>
          {(overview.actions.some((action) => action.command) ||
            overview.history.some((run) => run.operation === "apply" && ["applied", "pending"].includes(run.status))) && (
            <p className="mt-3 text-sm wrap-anywhere text-muted-foreground">
              Run the displayed command from <code>{root}</code> to review and approve the change in your terminal.
            </p>
          )}
          {overview.actions.length === 0 ? (
            <p className="mt-3 text-sm text-muted-foreground">No repair actions available.</p>
          ) : (
            <ul className="mt-4 grid min-w-0 gap-3 lg:grid-cols-2" aria-label="Proposed repair actions">
              {overview.actions.map((action) => (
                <li key={action.finding_indexes.join(",")} className="min-w-0 rounded-lg border border-border p-3 text-sm wrap-anywhere">
                  <h3 className="font-medium">{action.path}</h3>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {action.command ? "Low risk · config edit" : "Manual action · requires review"}
                  </p>
                  <p className="mt-2">{action.purpose}</p>
                  <ul aria-label="Verified findings" className="mt-2 list-disc pl-5 text-muted-foreground">
                    {action.finding_indexes.map((index) => <li key={index}>{overview.findings[index].message}</li>)}
                  </ul>
                  <h4 className="mt-3 text-xs font-medium">Prerequisites</h4>
                  <ul className="mt-1 list-disc pl-5 text-xs text-muted-foreground">
                    {action.prerequisites.map((item) => <li key={item}>{item}</li>)}
                  </ul>
                  {action.changes.length > 0 && <ChangePreview changes={action.changes} />}
                  {action.command && <div className="mt-3"><CommandBlock command={action.command} /></div>}
                </li>
              ))}
            </ul>
          )}
          <h3 className="mt-5 border-t border-border pt-4 text-sm font-medium">Execution history</h3>
          {overview.history.length ? (
            <ul className="mt-2 divide-y divide-border">
              {overview.history.map((run) => (
                <li key={run.id} className="py-3 text-sm wrap-anywhere">
                  <p className="font-medium">{run.path || "Repair"} · <span className="capitalize">{run.status.replaceAll("-", " ")}</span></p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    <time dateTime={run.timestamp}>{new Date(run.timestamp).toLocaleString()}</time> · {run.id}
                  </p>
                  <p className="mt-1 text-muted-foreground">{run.message}</p>
                  {run.errors !== null && (
                    <p className="mt-1 text-xs text-muted-foreground">Rescan found {run.errors} error(s) and {run.warnings} warning(s).</p>
                  )}
                  {run.operation === "apply" && ["applied", "pending"].includes(run.status) && (
                    <div className="mt-2"><CommandBlock command={`repodoctor fix --rollback ${run.id}`} /></div>
                  )}
                </li>
              ))}
            </ul>
          ) : <p className="mt-2 text-sm text-muted-foreground">No repair executions recorded.</p>}
        </>
      )}
    </section>
  );
}
