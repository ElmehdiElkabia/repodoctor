"use client";

import { ArrowLeftRight, Camera, History } from "lucide-react";
import { useEffect, useState, useSyncExternalStore } from "react";

import { ComparisonResults, summarizeComparison, type ComparisonRow } from "@/components/comparison-results";
import { LiveStatus } from "@/components/live-status";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type Health = "healthy" | "failed" | "unverified";
type Checkpoint = {
  id: number;
  captured_at: string;
  last_seen_at: string;
  git_commit: string | null;
  captures: number;
  health: Health;
};

type Entry = {
  checkpoint: Checkpoint;
  regression: boolean;
  drift: string[];
};

type Timeline = { entries: Entry[]; next_before: number | null; retention: number };

type HistoryComparison = {
  baseline: Checkpoint;
  candidate: Checkpoint;
  regression: boolean;
  transition: { rows: ComparisonRow[] };
};

const healthLabel = { healthy: "Healthy", failed: "Failed", unverified: "Unverified" };
const healthStyle = { healthy: "text-primary", failed: "text-danger", unverified: "text-muted-foreground" };

function subscribe() {
  return () => {};
}

function localHost() {
  return ["127.0.0.1", "localhost"].includes(window.location.hostname);
}

function serverSnapshot() {
  return false;
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, { cache: "no-store", ...options });
  const result = await response.json().catch(() => undefined);
  if (!response.ok) {
    throw new Error(typeof result?.detail === "string" ? result.detail : "Environment history is unavailable.");
  }
  return result;
}

function formatTime(value: string) {
  return new Date(value).toLocaleString();
}

export function EnvironmentTimeline() {
  const local = useSyncExternalStore(subscribe, localHost, serverSnapshot);
  const [page, setPage] = useState<Timeline>();
  const [baseline, setBaseline] = useState<number>();
  const [candidate, setCandidate] = useState<number>();
  const [comparison, setComparison] = useState<HistoryComparison>();
  const [busy, setBusy] = useState<"capture" | "compare" | "older">();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!local) return;
    const controller = new AbortController();
    request<Timeline>("/api/history", { signal: controller.signal }).then(
      (initial) => {
        if (controller.signal.aborted) return;
        setPage(initial);
        setBaseline(initial.entries[1]?.checkpoint.id);
        setCandidate(initial.entries[0]?.checkpoint.id);
      },
      (failure: Error) => {
        if (!controller.signal.aborted) setError(failure.message);
      },
    );
    return () => controller.abort();
  }, [local]);

  async function capture() {
    setBusy("capture");
    setError("");
    setNotice("");
    try {
      const checkpoint = await request<Checkpoint>("/api/history/capture", { method: "POST" });
      setNotice("Checkpoint #" + checkpoint.id + " recorded.");
      const latest = await request<Timeline>("/api/history");
      setPage(latest);
      setBaseline(latest.entries[1]?.checkpoint.id);
      setCandidate(latest.entries[0]?.checkpoint.id);
      setComparison(undefined);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not record a checkpoint.");
    } finally {
      setBusy(undefined);
    }
  }

  async function compareSelected() {
    if (!baseline || !candidate || baseline === candidate) return;
    setBusy("compare");
    setError("");
    setComparison(undefined);
    try {
      setComparison(await request<HistoryComparison>(
        `/api/history/compare?baseline=${baseline}&candidate=${candidate}`,
      ));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not compare checkpoints.");
    } finally {
      setBusy(undefined);
    }
  }

  async function loadOlder() {
    if (!page?.next_before) return;
    setBusy("older");
    setError("");
    try {
      const older = await request<Timeline>(`/api/history?before=${page.next_before}`);
      setPage({ ...older, entries: [...page.entries, ...older.entries] });
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not load older checkpoints.");
    } finally {
      setBusy(undefined);
    }
  }

  return (
    <main id="main" className="mx-auto max-w-6xl px-5 py-10 sm:px-8 sm:py-14">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Environment history</h1>
          <p className="mt-2 text-sm leading-6 text-muted-foreground">Follow local checkpoints and compare what changed before a failure.</p>
        </div>
        {local && (
          <Button onClick={capture} disabled={busy !== undefined || (!page && !error)}>
            <Camera aria-hidden /> {busy === "capture" ? "Recording…" : "Record snapshot"}
          </Button>
        )}
      </div>
      {error && <p role="alert" className="mt-4 rounded-md border border-danger/30 p-3 text-sm text-danger">{error}</p>}
      <LiveStatus
        message={
          busy === "capture"
            ? "Recording a checkpoint…"
            : busy === "compare"
              ? "Comparing checkpoints…"
              : comparison
                ? `Comparison ready${comparison.regression ? ", healthy to failed" : ""}: ${summarizeComparison(comparison.transition.rows)}`
                : notice
        }
      />
      {notice && <p className="mt-4 text-sm text-primary">{notice}</p>}
      {!local ? (
        <p className="mt-6 rounded-xl border border-border bg-card p-5 text-sm">Open the local dashboard with <code>repodoctor dashboard .</code> to view saved checkpoints.</p>
      ) : page?.entries.length ? (
        <>
          <section aria-labelledby="timeline-heading" className="mt-7 rounded-xl border border-border bg-card p-4 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 id="timeline-heading" className="font-semibold">Checkpoint timeline</h2>
                <p className="mt-1 text-xs text-muted-foreground">Keeps up to {page.retention} checkpoints for this checkout.</p>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <p className="text-xs text-muted-foreground">
                  Baseline {baseline ? `#${baseline}` : "—"} · Candidate {candidate ? `#${candidate}` : "—"}
                </p>
                <Button
                  variant="outline"
                  disabled={!baseline || !candidate || baseline === candidate || busy !== undefined}
                  onClick={compareSelected}
                >
                  <ArrowLeftRight aria-hidden /> {busy === "compare" ? "Comparing…" : "Compare checkpoints"}
                </Button>
              </div>
            </div>
            <ol className="mt-5 ml-2 border-l border-border pl-5">
              {page.entries.map(({ checkpoint, drift, regression }) => (
                <li key={checkpoint.id} className="relative border-b border-border py-3 last:border-0">
                  <span aria-hidden className={cn(
                    "absolute top-5 -left-[1.55rem] size-2.5 rounded-full border border-card bg-muted-foreground",
                    checkpoint.health === "healthy" && "bg-primary",
                    checkpoint.health === "failed" && "bg-danger",
                  )} />
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-medium">
                        #{checkpoint.id} <span className={cn("ml-2 text-sm", healthStyle[checkpoint.health])}>
                          {regression ? "Healthy → failed" : healthLabel[checkpoint.health]}
                        </span>
                      </p>
                      <p className="mt-1 text-xs wrap-anywhere text-muted-foreground">
                        <time dateTime={checkpoint.captured_at}>{formatTime(checkpoint.captured_at)}</time>
                        {checkpoint.git_commit && <> · <code title={checkpoint.git_commit}>{checkpoint.git_commit.slice(0, 12)}</code></>}
                      </p>
                      {checkpoint.captures > 1 && (
                        <p className="mt-1 text-xs text-muted-foreground">
                          {checkpoint.captures} observations · Last seen <time dateTime={checkpoint.last_seen_at}>{formatTime(checkpoint.last_seen_at)}</time>
                        </p>
                      )}
                      {drift.length > 0 && <p className="mt-1 text-xs text-muted-foreground">Drift · {drift.join(", ")}</p>}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Button className="h-8 px-2.5 text-xs" variant={baseline === checkpoint.id ? "default" : "outline"}
                        aria-label={`Use checkpoint #${checkpoint.id} as baseline`}
                        aria-pressed={baseline === checkpoint.id} disabled={busy !== undefined}
                        onClick={() => { setBaseline(checkpoint.id); setComparison(undefined); }}>
                        Baseline
                      </Button>
                      <Button className="h-8 px-2.5 text-xs" variant={candidate === checkpoint.id ? "default" : "outline"}
                        aria-label={`Use checkpoint #${checkpoint.id} as candidate`}
                        aria-pressed={candidate === checkpoint.id} disabled={busy !== undefined}
                        onClick={() => { setCandidate(checkpoint.id); setComparison(undefined); }}>
                        Candidate
                      </Button>
                    </div>
                  </div>
                </li>
              ))}
            </ol>
            {page.next_before !== null && (
              <Button variant="outline" className="mt-4" disabled={busy !== undefined} onClick={loadOlder}>
                {busy === "older" ? "Loading…" : "Load older checkpoints"}
              </Button>
            )}
          </section>
          {comparison && (
            <div className="mt-6">
              <p className="text-sm font-medium">
                #{comparison.baseline.id} ({healthLabel[comparison.baseline.health]}) → #{comparison.candidate.id} ({healthLabel[comparison.candidate.health]})
              </p>
              {comparison.regression && (
                <p className="mt-1 text-sm font-medium text-danger">Healthy → failed between selected checkpoints</p>
              )}
              <p className="mt-1 text-sm text-muted-foreground">
                Changes in this interval can guide investigation. Timing alone does not establish the cause.
              </p>
              <ComparisonResults rows={comparison.transition.rows} includeMatches={false} />
            </div>
          )}
        </>
      ) : page ? (
        <div className="mt-6 rounded-xl border border-border bg-card p-5">
          <History className="mb-2 text-primary" size={19} aria-hidden />
          <p className="text-sm">Record a snapshot to start the timeline.</p>
        </div>
      ) : !error ? <p role="status" className="mt-6 text-sm text-muted-foreground">Loading environment history…</p> : null}
    </main>
  );
}
