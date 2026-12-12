"use client";

import { ArrowLeft, ArrowLeftRight, FileJson } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Button, buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const snapshotLimit = 512 * 1024;
const relevance = {
  impact: { label: "Potential impact", className: "text-danger" },
  review: { label: "Review", className: "text-caution" },
  context: { label: "Context", className: "text-muted-foreground" },
  same: { label: "Same", className: "text-muted-foreground" },
};

type ComparisonRow = {
  category: string;
  name: string;
  baseline: string;
  candidate: string;
  relevance: keyof typeof relevance;
  explanation: string;
  action: string | null;
};

async function readSnapshot(file: File) {
  if (file.size > snapshotLimit) throw new Error("Each snapshot must be 512 KiB or smaller.");
  try {
    return new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
  } catch {
    throw new Error("Choose readable UTF-8 snapshot files.");
  }
}

export function SnapshotComparison() {
  const [baseline, setBaseline] = useState<File>();
  const [candidate, setCandidate] = useState<File>();
  const [rows, setRows] = useState<ComparisonRow[]>();
  const [showSame, setShowSame] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  function selectFile(side: "baseline" | "candidate", file?: File) {
    (side === "baseline" ? setBaseline : setCandidate)(file);
    setRows(undefined);
    setError("");
    setShowSame(false);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!baseline || !candidate || loading) return;
    if (!["127.0.0.1", "localhost"].includes(window.location.hostname)) {
      setError("Open the local dashboard with repodoctor dashboard . to compare snapshots.");
      return;
    }
    setLoading(true);
    setError("");
    setRows(undefined);
    try {
      const [a, b] = await Promise.all([readSnapshot(baseline), readSnapshot(candidate)]);
      const response = await fetch("/api/snapshots/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ baseline: a, candidate: b }),
        cache: "no-store",
      });
      if (!response.ok) {
        const result = await response.json().catch(() => undefined);
        throw new Error(typeof result?.detail === "string" ? result.detail : "The local comparison failed.");
      }
      setRows(await response.json());
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not compare snapshots.");
    } finally {
      setLoading(false);
    }
  }

  const changed = rows?.filter((row) => row.relevance !== "same") ?? [];
  const visible = showSame ? rows : changed;

  return (
    <main id="main" className="mx-auto max-w-6xl px-5 py-10 sm:px-8 sm:py-14">
      <Link href="/dashboard/" className={cn(buttonVariants({ variant: "ghost" }), "-ml-2 mb-4")}>
        <ArrowLeft aria-hidden /> Dashboard
      </Link>
      <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Compare environments</h1>
      <p className="mt-3 text-sm leading-6 text-muted-foreground">
        Choose two JSON files exported with <code>repodoctor snapshot</code>. Use a working machine as the baseline when available.
      </p>
      <form onSubmit={submit} className="mt-7">
        <fieldset disabled={loading} className="grid min-w-0 gap-3 sm:grid-cols-2">
          {(["baseline", "candidate"] as const).map((side) => (
            <label key={side} className="min-w-0 rounded-xl border border-border bg-card p-4 sm:p-5">
              <span className="mb-3 flex items-center gap-2 text-sm font-medium capitalize">
                <FileJson size={17} className="text-primary" aria-hidden /> {side} snapshot
              </span>
              <input
                type="file"
                accept=".json,application/json"
                onChange={(event) => selectFile(side, event.target.files?.[0])}
                className="block w-full min-w-0 rounded-md text-sm text-muted-foreground file:mr-3 file:rounded-md file:border file:border-border file:bg-background file:px-3 file:py-1.5 file:text-foreground focus-visible:outline-2 focus-visible:outline-ring"
                required
              />
            </label>
          ))}
        </fieldset>
        <Button type="submit" disabled={!baseline || !candidate || loading} className="mt-4">
          <ArrowLeftRight aria-hidden /> {loading ? "Comparing…" : "Compare snapshots"}
        </Button>
      </form>
      {error && <p role="alert" className="mt-4 rounded-lg border border-danger/30 bg-danger/5 p-3 text-sm text-danger">{error}</p>}
      {rows && (
        <section aria-labelledby="differences-heading" className="mt-8 rounded-xl border border-border bg-card">
          <div className="flex flex-wrap items-center justify-between gap-3 p-4 sm:p-5">
            <div>
              <h2 id="differences-heading" className="font-semibold">Snapshot comparison</h2>
              <p role="status" className="mt-1 text-sm text-muted-foreground">
                {changed.length} {changed.length === 1 ? "difference" : "differences"} · {changed.filter((row) => row.relevance === "impact").length} with potential impact
              </p>
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={showSame} onChange={(event) => setShowSame(event.target.checked)} className="accent-primary" />
              Show matching observations
            </label>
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
      )}
    </main>
  );
}
