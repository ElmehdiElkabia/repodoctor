"use client";

import {
  AlertTriangle,
  CircleCheck,
  CircleX,
  ChevronDown,
  Download,
  Folder,
  RefreshCw,
  Terminal,
} from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState, useSyncExternalStore, type ReactNode } from "react";

import { CommandBlock, CopyButton } from "@/components/copy-button";
import { LiveStatus } from "@/components/live-status";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  downloadReport,
  scan,
  type CheckResult,
  type CheckStatus,
  type Report,
} from "@/lib/report";
import type { DemoSample } from "@/lib/demo";
import type { RootCause } from "@/lib/root-causes";
import { cn } from "@/lib/utils";
import { HealthCardView } from "./health-card-view";
import { LabsPanel } from "./labs-panel";
import { OnboardingGuideView } from "./onboarding-guide";
import { RepairView } from "./repair-view";
import { RootCauseExplorer } from "./root-cause-explorer";

const DependencyMapView = dynamic(
  () => import("./dependency-map").then((module) => module.DependencyMapView),
  {
    ssr: false,
    loading: () => (
      <p role="status" className="mt-8 text-sm text-muted-foreground">
        Loading the dependency map…
      </p>
    ),
  },
);

const results = {
  passed: { label: "Passed", icon: CircleCheck, color: "text-primary" },
  failed: { label: "Failed", icon: CircleX, color: "text-danger" },
  warning: { label: "Warnings", icon: AlertTriangle, color: "text-caution" },
} as const;
const filters = ["all", "failed", "warning", "passed"] as const;

const verificationCommands: Record<string, string> = {
  "python-runtime": "python --version",
  "node-runtime": "node --version",
  docker: "docker version",
};

function subscribe() {
  return () => {};
}

function isLoopback() {
  return ["localhost", "127.0.0.1"].includes(window.location.hostname);
}

function serverSnapshot() {
  return false;
}

function CheckRow({ check, report }: { check: CheckResult; report: Report }) {
  const { label, icon: Icon, color } = results[check.status];
  const related = check.finding_indexes.map((index) => report.findings[index]);
  const verification = verificationCommands[check.id];
  const command = verification ?? "repodoctor explain .";
  const heading = (
    <>
      <Icon size={17} className={cn("shrink-0", color)} aria-hidden />
      <span className="flex-1 text-sm font-medium">{check.title}</span>
      <span className={cn("text-xs font-medium", color)}>
        {check.status === "warning" ? "Warning" : label}
      </span>
    </>
  );

  return related.length ? (
    <details
      className="group border-t border-border"
      open={check.status === "failed"}
    >
      <summary className="flex min-h-14 cursor-pointer list-none items-center gap-3 px-4 hover:bg-muted/50 sm:px-6 [&::-webkit-details-marker]:hidden">
        {heading}
        <ChevronDown
          size={15}
          aria-hidden
          className="shrink-0 text-muted-foreground transition-transform group-open:rotate-180"
        />
      </summary>
      <div className="mx-4 mb-4 rounded-lg border border-border bg-background px-4 sm:mx-6 sm:ml-13">
        {related.map((finding, index) => (
          <div
            key={check.finding_indexes[index]}
            className="border-b border-border py-3.5 last:border-0"
          >
            <h3 className="text-sm font-medium wrap-anywhere">
              {finding.message}
            </h3>
            <p className="mt-1 font-mono text-[11px] wrap-anywhere text-muted-foreground">
              {finding.path}
              {finding.line !== null ? `:${finding.line}` : ""} · {finding.code}
            </p>
            <p className="mt-2 text-sm leading-6 wrap-anywhere text-muted-foreground">
              {finding.recommendation}
            </p>
          </div>
        ))}
        <div className="flex min-w-0 items-center justify-between gap-2 border-t border-border py-2">
          <div className="min-w-0">
            <p className="mb-1 text-xs text-muted-foreground">
              {verification
                ? "Verify in your terminal"
                : "From the scanned repository"}
            </p>
            <code className="font-mono text-xs wrap-anywhere text-primary">
              {command}
            </code>
          </div>
          <CopyButton
            text={command}
            label={`Copy command for ${check.title}`}
          />
        </div>
      </div>
    </details>
  ) : (
    <div className="flex min-h-14 items-center gap-3 border-t border-border px-4 sm:px-6">
      {heading}
      <span className="w-[15px]" />
    </div>
  );
}

export function Dashboard({
  sample,
  title = "Diagnostic dashboard",
  toolbar,
  children,
}: {
  // A saved report shown without a scan, as on the public demo page.
  sample?: DemoSample;
  title?: string;
  toolbar?: ReactNode;
  children?: ReactNode;
} = {}) {
  const local = useSyncExternalStore(subscribe, isLoopback, serverSnapshot);
  const [report, setReport] = useState<Report | undefined>(sample?.report);
  const [scanCount, setScanCount] = useState(0);
  const [view, setView] = useState<
    "results" | "map" | "causes" | "repairs" | "onboarding" | "health"
  >("results");
  const [highlightedCause, setHighlightedCause] = useState<RootCause>();
  const [filter, setFilter] = useState<(typeof filters)[number]>("all");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function runScan() {
    if (sample || !isLoopback()) return;
    setLoading(true);
    setError("");
    try {
      setReport(await scan());
      setScanCount((count) => count + 1);
      setHighlightedCause(undefined);
      setFilter("all");
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Could not complete the scan.",
      );
    } finally {
      setLoading(false);
    }
  }

  const visible = report?.checks.filter(
    (check) => filter === "all" || check.status === filter,
  );
  const statuses = Object.keys(results) as CheckStatus[];

  const errorCount =
    report?.findings.filter((finding) => finding.severity === "error").length ?? 0;
  const announcement = loading
    ? "Checking the repository and local environment…"
    : error || sample
      ? ""
      : report
        ? `Scan complete: ${errorCount} ${errorCount === 1 ? "error" : "errors"} and ${report.findings.length - errorCount} ${report.findings.length - errorCount === 1 ? "warning" : "warnings"}.`
        : "";

  return (
    <main id="main" className="mx-auto max-w-6xl px-5 py-10 sm:px-8 sm:py-14">
      <LiveStatus message={announcement} />
      <div className="flex flex-wrap items-start justify-between gap-5">
        <div className="min-w-0 max-w-full">
          <h1 className="text-3xl font-semibold tracking-[-0.045em] sm:text-4xl">
            {title}
          </h1>
          {report ? (
            <p className="mt-3 flex items-start gap-2 font-mono text-xs wrap-anywhere text-muted-foreground">
              <Folder size={15} className="shrink-0" aria-hidden />{" "}
              {report.root}
            </p>
          ) : (
            <p className="mt-3 text-sm text-muted-foreground">
              Review the checks for your local repository.
            </p>
          )}
        </div>
        {(local || sample) && (
          <div className="flex flex-wrap gap-2">
            {report && (
              <Button variant="outline" onClick={() => downloadReport(report)}>
                <Download aria-hidden /> Export JSON
              </Button>
            )}
            {!sample && (
              <Button disabled={loading} onClick={runScan}>
                <RefreshCw
                  aria-hidden
                  className={loading ? "motion-safe:animate-spin" : undefined}
                />
                {loading ? "Scanning…" : report ? "Rescan" : "Run scan"}
              </Button>
            )}
          </div>
        )}
      </div>
      {toolbar}
      {error && (
        <p
          role="alert"
          className="mt-6 rounded-lg border border-danger/30 bg-danger/5 p-4 text-sm text-danger"
        >
          {error}
          {report ? " Showing the last successful scan." : ""}
        </p>
      )}
      {!local && !sample ? (
        <Card className="mt-8 max-w-xl p-5 sm:p-7">
          <Terminal size={21} className="mb-4 text-primary" aria-hidden />
          <h2 className="font-semibold">Run the dashboard locally</h2>
          <p className="mt-2 mb-4 text-sm leading-6 text-muted-foreground">
            Start RepoDoctor in your terminal and open the localhost address it
            prints.
          </p>
          <CommandBlock command="repodoctor dashboard ." />
          <div className="mt-4 flex flex-wrap gap-2">
            <Link
              href="/docs/#dashboard"
              className={buttonVariants({ variant: "outline" })}
            >
              Dashboard setup
            </Link>
            <Link href="/demo/" className={buttonVariants({ variant: "ghost" })}>
              Explore the demo
            </Link>
          </div>
        </Card>
      ) : !report ? (
        <div className="mt-8 rounded-xl border border-border bg-card p-5 text-sm text-muted-foreground sm:p-7">
          {loading
            ? "Checking the repository and local environment…"
            : "Run a scan to see the checks and recommended actions for the repository selected in your terminal."}
        </div>
      ) : (
        <>
          <p className="mt-4 text-sm text-muted-foreground">
            {report.projects
              .map((kind) => (kind === "python" ? "Python" : "Node.js"))
              .join(" · ") || "No project type detected"}
            {" · "}
            {report.files_checked} Python{" "}
            {report.files_checked === 1 ? "file" : "files"} checked
          </p>
          <dl
            aria-label="Scan summary"
            className="mt-8 grid grid-cols-3 divide-x divide-border overflow-hidden rounded-xl border border-border bg-card"
          >
            {statuses.map((status) => {
              const { label, icon: Icon, color } = results[status];
              return (
                <div key={status} className="min-w-0 p-3.5 sm:p-5">
                  <dt className="flex items-center gap-1.5 text-xs text-muted-foreground sm:gap-2 sm:text-sm">
                    <Icon
                      size={15}
                      className={cn("hidden sm:block", color)}
                      aria-hidden
                    />
                    {label}
                  </dt>
                  <dd
                    className={cn(
                      "mt-2 text-2xl font-semibold tabular-nums sm:text-3xl",
                      color,
                    )}
                  >
                    {
                      report.checks.filter((check) => check.status === status)
                        .length
                    }
                  </dd>
                </div>
              );
            })}
          </dl>
          <div
            role="group"
            aria-label="Report view"
            className="mt-6 flex flex-wrap gap-2"
          >
            <Button
              variant={view === "results" ? "default" : "outline"}
              aria-pressed={view === "results"}
              onClick={() => setView("results")}
            >
              Diagnostic results
            </Button>
            <Button
              variant={view === "map" ? "default" : "outline"}
              aria-pressed={view === "map"}
              onClick={() => setView("map")}
            >
              Dependency map
            </Button>
            <Button
              variant={view === "causes" ? "default" : "outline"}
              aria-pressed={view === "causes"}
              onClick={() => setView("causes")}
            >
              Root Cause Explorer
            </Button>
            <Button
              variant={view === "repairs" ? "default" : "outline"}
              aria-pressed={view === "repairs"}
              onClick={() => setView("repairs")}
            >
              Smart Repair
            </Button>
            <Button
              variant={view === "onboarding" ? "default" : "outline"}
              aria-pressed={view === "onboarding"}
              onClick={() => setView("onboarding")}
            >
              Onboarding
            </Button>
            <Button
              variant={view === "health" ? "default" : "outline"}
              aria-pressed={view === "health"}
              onClick={() => setView("health")}
            >
              Health card
            </Button>
          </div>
          {view === "health" ? (
            <HealthCardView key={scanCount} preset={sample?.health} />
          ) : view === "onboarding" ? (
            <OnboardingGuideView report={report} />
          ) : view === "repairs" ? (
            <RepairView key={scanCount} root={report.root} preset={sample?.repairs} />
          ) : view === "map" ? (
            <DependencyMapView
              report={report}
              highlightedCause={highlightedCause}
              onClearHighlight={() => setHighlightedCause(undefined)}
            />
          ) : view === "causes" ? (
            <RootCauseExplorer
              report={report}
              onShowMap={(cause) => {
                setHighlightedCause(cause);
                setView("map");
              }}
            />
          ) : (
            <>
              <section
                aria-labelledby="results-heading"
                aria-busy={loading}
                className="mt-8 overflow-hidden rounded-xl border border-border bg-card"
              >
                <header className="flex flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
                  <h2 id="results-heading" className="text-base font-semibold">
                    Diagnostic results
                  </h2>
                  <div
                    role="group"
                    aria-label="Filter diagnostic results"
                    className="flex flex-wrap gap-1 rounded-md border border-border bg-background p-1"
                  >
                    {filters.map((item) => (
                      <button
                        key={item}
                        type="button"
                        aria-pressed={filter === item}
                        onClick={() => setFilter(item)}
                        className={cn(
                          "rounded px-2.5 py-1.5 text-xs font-medium focus-visible:outline-2 focus-visible:outline-ring",
                          filter === item
                            ? "bg-muted text-foreground"
                            : "text-muted-foreground hover:text-foreground",
                        )}
                      >
                        {item === "all" ? "All" : results[item].label}
                      </button>
                    ))}
                  </div>
                </header>
                {visible?.length ? (
                  visible.map((check) => (
                    <CheckRow key={check.id} check={check} report={report} />
                  ))
                ) : (
                  <p
                    role="status"
                    className="border-t border-border px-6 py-9 text-center text-sm text-muted-foreground"
                  >
                    No checks match this filter.
                  </p>
                )}
              </section>
              {report.labs && <LabsPanel labs={report.labs} />}
            </>
          )}
        </>
      )}
      {children}
    </main>
  );
}
