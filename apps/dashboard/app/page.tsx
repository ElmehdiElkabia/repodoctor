"use client";

import {
  Activity,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Download,
  FileCode2,
  Folder,
  RefreshCw,
} from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

type Severity = "error" | "warning";
type Filter = "all" | Severity;
type Finding = {
  severity: Severity;
  code: string;
  message: string;
  path: string;
  line: number | null;
  recommendation: string;
};
type Report = {
  root: string;
  projects: ("python" | "node")[];
  files_checked: number;
  findings: Finding[];
};

async function scan(signal?: AbortSignal): Promise<Report> {
  const response = await fetch("/api/scan", { method: "POST", signal, cache: "no-store" });
  if (!response.ok) {
    throw new Error(response.status === 409 ? "A scan is already running. Try again shortly." : "The local scan failed. Check that RepoDoctor is running and the repository is accessible.");
  }
  return response.json();
}

function download(report: Report) {
  const link = document.createElement("a");
  const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }));
  link.href = url;
  link.download = "repodoctor-report.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function FindingRow({ finding }: { finding: Finding }) {
  const isError = finding.severity === "error";
  const Icon = isError ? AlertCircle : AlertTriangle;
  return (
    <li className="flex items-start gap-4 border-t border-border px-5 py-5 sm:px-6">
      <div className={cn("mt-0.5 rounded-lg p-2", isError ? "bg-danger/10 text-danger" : "bg-caution/10 text-caution")}>
        <Icon className="size-4" aria-hidden />
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h3 className="font-semibold break-words">{finding.message}</h3>
          <span className={cn("text-xs font-semibold capitalize", isError ? "text-danger" : "text-caution")}>{finding.severity}</span>
        </div>
        <p className="mt-1.5 font-mono text-xs leading-relaxed break-all text-muted-foreground">
          {finding.path}{finding.line !== null ? `:${finding.line}` : ""} · {finding.code}
        </p>
        <p className="mt-2.5 text-sm leading-relaxed text-foreground/85">{finding.recommendation}</p>
      </div>
    </li>
  );
}

const filterOptions: { key: Filter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "error", label: "Errors" },
  { key: "warning", label: "Warnings" },
];

export default function Dashboard() {
  const [report, setReport] = useState<Report>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState<Filter>("all");

  useEffect(() => {
    const controller = new AbortController();
    scan(controller.signal).then(setReport).catch((failure: unknown) => {
      if (!controller.signal.aborted) {
        setError(failure instanceof Error ? failure.message : "Could not complete the scan.");
      }
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, []);

  async function rescan() {
    setError("");
    setLoading(true);
    try {
      setReport(await scan());
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not complete the scan.");
    } finally {
      setLoading(false);
    }
  }

  const findings = report?.findings ?? [];
  const errors = findings.filter((finding) => finding.severity === "error").length;
  const warnings = findings.length - errors;
  const visibleFindings = filter === "all" ? findings : findings.filter((finding) => finding.severity === filter);
  const metrics = [
    { label: "Errors", count: errors, icon: AlertCircle, color: "text-danger", background: "bg-danger/10" },
    { label: "Warnings", count: warnings, icon: AlertTriangle, color: "text-caution", background: "bg-caution/10" },
    { label: "Python files checked", count: report?.files_checked, icon: FileCode2, color: "text-primary", background: "bg-primary/10" },
  ];

  return (
    <>
      <header className="border-b border-border/80">
        <div className="mx-auto flex h-17 max-w-6xl items-center gap-3 px-5 sm:px-8">
          <span className="rounded-lg bg-primary p-2 text-primary-foreground"><Activity className="size-5" aria-hidden /></span>
          <span className="text-lg font-semibold tracking-tight">RepoDoctor</span>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-5 pt-10 pb-16 sm:px-8 sm:pt-14">
        <section aria-labelledby="overview-heading">
          <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-5">
            <div className="min-w-0 flex-1 basis-78">
              <h1 id="overview-heading" className="text-3xl font-semibold tracking-tight sm:text-4xl">Environment overview</h1>
              <p className="mt-3 flex items-start gap-2 font-mono text-xs break-all text-muted-foreground sm:text-sm">
                <Folder className="size-4 shrink-0" aria-hidden />
                {report?.root ?? "Local repository"}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" disabled={!report} onClick={() => report && download(report)}>
                <Download aria-hidden /> Export JSON
              </Button>
              <Button disabled={loading} onClick={rescan}>
                <RefreshCw className={loading ? "motion-safe:animate-spin" : undefined} aria-hidden />
                {loading ? "Scanning…" : "Rescan"}
              </Button>
            </div>
          </div>
          {report && report.projects.length > 0 && (
            <ul aria-label="Detected project types" className="mt-4 flex flex-wrap gap-2">
              {report.projects.map((project) => (
                <li key={project} className="rounded-md border border-border bg-muted/70 px-2.5 py-1 font-mono text-xs">
                  {project === "python" ? "Python" : "Node.js"}
                </li>
              ))}
            </ul>
          )}
          {error && <p role="alert" className="mt-5 rounded-lg border border-danger/30 bg-danger/5 p-4 text-sm text-danger">{error}</p>}
          <dl className="mt-8 grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
            {metrics.map(({ label, count, icon: Icon, color, background }) => (
              <Card key={label} className="relative flex flex-col gap-2 p-5">
                <dt className="pr-10 text-sm font-medium text-muted-foreground">
                  {label}
                  <span className={cn("absolute top-5 right-5 rounded-lg p-2", background, color)} aria-hidden>
                    <Icon className="size-4" />
                  </span>
                </dt>
                <dd className="text-3xl leading-tight font-semibold tabular-nums">{report ? count : "—"}</dd>
              </Card>
            ))}
          </dl>
        </section>
        <section aria-labelledby="findings-heading" className="mt-9">
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-3 p-5 sm:px-6">
              <h2 id="findings-heading" className="text-xl font-semibold tracking-tight">Findings</h2>
              <div aria-label="Filter findings by severity" role="group" className="flex gap-1 rounded-lg border border-border bg-background p-1">
                {filterOptions.map(({ key, label }) => (
                  <button
                    key={key}
                    type="button"
                    aria-pressed={filter === key}
                    className={cn("rounded-md px-3 py-1.5 text-xs font-semibold focus-visible:outline-2 focus-visible:outline-ring", filter === key ? "bg-muted text-foreground" : "text-muted-foreground hover:text-foreground")}
                    onClick={() => setFilter(key)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <div aria-busy={loading}>
              {visibleFindings.length > 0 ? (
                <ul>
                  {visibleFindings.map((finding, index) => <FindingRow key={`${finding.code}-${finding.path}-${index}`} finding={finding} />)}
                </ul>
              ) : (
                <div className="flex flex-col items-center gap-3 border-t border-border px-5 py-14 text-center" role="status">
                  {!loading && report && findings.length === 0 && <CheckCircle2 className="size-7 text-primary" aria-hidden />}
                  <p className="text-sm font-medium text-muted-foreground">
                    {loading ? "Checking the local environment…" : !report ? "Scan results are unavailable" : findings.length === 0 ? "No issues found" : "No findings match this filter"}
                  </p>
                </div>
              )}
            </div>
          </Card>
        </section>
      </main>
    </>
  );
}
