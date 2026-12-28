"use client";

import { FlaskConical, Terminal } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Dashboard } from "@/app/dashboard/report-view";
import { CommandBlock } from "@/components/copy-button";
import { ComparisonResults } from "@/components/comparison-results";
import { LiveStatus } from "@/components/live-status";
import { Button, buttonVariants } from "@/components/ui/button";
import { parseDemoData } from "@/lib/demo";
import { cn } from "@/lib/utils";
import samples from "@/demo/samples.json";

// Validated once at module load: a stale file fails the build's prerender.
const demo = parseDemoData(samples);

function countLabel(count: number, noun: string) {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

export function DemoView() {
  const [selectedId, setSelectedId] = useState(demo.samples[0].id);
  const [announcement, setAnnouncement] = useState("");
  const sample =
    demo.samples.find(({ id }) => id === selectedId) ?? demo.samples[0];

  function choose(id: string) {
    const next = demo.samples.find((item) => item.id === id);
    if (!next || id === selectedId) return;
    const errors = next.report.findings.filter(
      ({ severity }) => severity === "error",
    ).length;
    setSelectedId(id);
    setAnnouncement(
      `Showing ${next.title}: ${countLabel(errors, "error")} and ${countLabel(next.report.findings.length - errors, "warning")}.`,
    );
  }

  const picker = (
    <section aria-labelledby="demo-heading" className="mt-6">
      <div className="rounded-xl border border-caution/30 bg-caution/5 p-4 text-sm leading-6 sm:p-5">
        <h2
          id="demo-heading"
          className="flex items-center gap-2 font-semibold text-caution"
        >
          <FlaskConical size={17} aria-hidden /> Sample data
        </h2>
        <p className="mt-1 text-muted-foreground">
          These are real RepoDoctor {demo.repodoctor_version} reports of the
          intentionally broken projects in <code>examples/</code>, saved on{" "}
          <time dateTime={demo.captured_on}>{demo.captured_on}</time> on{" "}
          {demo.platform.os} {demo.platform.architecture}. Runtime, Docker, and
          port results describe that machine. Nothing on this page scans your
          computer or sends data anywhere.
        </p>
      </div>
      <div
        role="group"
        aria-label="Sample project"
        className="mt-5 flex flex-wrap gap-2"
      >
        {demo.samples.map(({ id, title }) => (
          <Button
            key={id}
            variant={id === sample.id ? "default" : "outline"}
            aria-pressed={id === sample.id}
            onClick={() => choose(id)}
          >
            {title}
          </Button>
        ))}
      </div>
      <p className="mt-3 text-sm leading-6 text-muted-foreground">
        {sample.description}
      </p>
    </section>
  );

  return (
    <>
      <LiveStatus message={announcement} />
      <Dashboard
        key={sample.id}
        sample={sample}
        title="Interactive demo"
        toolbar={picker}
      >
        <section
          aria-labelledby="demo-comparison-heading"
          className="mt-14 border-t border-border pt-10"
        >
          <h2
            id="demo-comparison-heading"
            className="text-xl font-semibold tracking-tight"
          >
            Works on my machine
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
            Two snapshots of <code>{demo.comparison.example}</code> on the same
            machine. Baseline: {demo.comparison.baseline.toLowerCase()}.
            Candidate: {demo.comparison.candidate.toLowerCase()}. Snapshots
            record variable names and presence, never values.
          </p>
          <ComparisonResults rows={demo.comparison.rows} />
        </section>
        <section
          aria-labelledby="demo-next-heading"
          className="mt-14 rounded-xl border border-border bg-card p-5 sm:p-7"
        >
          <h2
            id="demo-next-heading"
            className="flex items-center gap-2 font-semibold"
          >
            <Terminal size={18} aria-hidden className="text-primary" /> Check
            your own project
          </h2>
          <p className="mt-2 mb-4 max-w-2xl text-sm leading-6 text-muted-foreground">
            RepoDoctor runs on your computer and never uploads your code. Install
            it, then open the dashboard for any repository.
          </p>
          <CommandBlock command="repodoctor dashboard ." />
          <Link
            href="/docs/#quick-start"
            className={cn(buttonVariants({ variant: "outline" }), "mt-4")}
          >
            Installation guide
          </Link>
        </section>
      </Dashboard>
    </>
  );
}
