import { FlaskConical } from "lucide-react";

import type { LabStatus, LabsReport } from "@/lib/labs";
import { cn } from "@/lib/utils";

const statuses: Record<LabStatus, { label: string; color: string }> = {
  passed: { label: "Passed", color: "text-primary" },
  warning: { label: "Warning", color: "text-caution" },
  failed: { label: "Failed", color: "text-danger" },
  skipped: { label: "Skipped", color: "text-muted-foreground" },
};

export function LabsPanel({ labs }: { labs: LabsReport }) {
  if (labs.enabled.length === 0 && labs.notices.length === 0) return null;
  return (
    <section
      aria-labelledby="labs-heading"
      className="mt-6 rounded-xl border border-dashed border-input bg-card p-4 sm:p-6"
    >
      <h2
        id="labs-heading"
        className="flex items-center gap-2 text-base font-semibold"
      >
        <FlaskConical size={17} aria-hidden className="text-caution" /> Labs
      </h2>
      <p className="mt-1 text-sm leading-6 text-muted-foreground">
        Experimental checks enabled in this project&apos;s configuration. They
        are not counted in the results above or in the CLI exit code.
      </p>
      <ul className="mt-4 space-y-4">
        {labs.experiments.map((experiment) => {
          const status = statuses[experiment.status];
          return (
            <li
              key={experiment.id}
              className="rounded-lg border border-border bg-background p-4"
            >
              <h3 className="flex flex-wrap items-baseline justify-between gap-2 text-sm font-semibold">
                {experiment.title}
                <span className={cn("text-xs font-medium", status.color)}>
                  {status.label}
                </span>
              </h3>
              {experiment.findings.length > 0 && (
                <ul className="mt-3 space-y-3">
                  {experiment.findings.map((finding, index) => (
                    <li
                      key={index}
                      className="border-l border-border pl-3 text-sm leading-5"
                    >
                      <p className="break-words">
                        <span
                          className={cn(
                            "mr-2 text-xs font-medium",
                            finding.severity === "error"
                              ? "text-danger"
                              : "text-caution",
                          )}
                        >
                          {finding.severity === "error" ? "Error" : "Warning"}
                        </span>
                        {finding.message}
                      </p>
                      <code className="mt-1 block text-xs break-all text-muted-foreground">
                        {finding.path} · {finding.code}
                      </code>
                      <p className="mt-1 text-xs break-words text-muted-foreground">
                        {finding.recommendation}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
              {experiment.notes.map((note) => (
                <p key={note} className="mt-2 text-xs text-muted-foreground">
                  {note}
                </p>
              ))}
            </li>
          );
        })}
      </ul>
      {labs.notices.map((notice) => (
        <p key={notice} className="mt-3 text-sm text-caution">
          {notice}
        </p>
      ))}
    </section>
  );
}
