"use client";

import { CircleCheck, CircleDot, ClipboardList, Eye } from "lucide-react";

import { CopyButton } from "@/components/copy-button";
import { phases, type OnboardingStep, type StepStatus } from "@/lib/onboarding";
import type { Report } from "@/lib/report";
import { cn } from "@/lib/utils";

const statuses: Record<
  StepStatus,
  { label: string; icon: typeof CircleCheck; color: string }
> = {
  done: { label: "Ready", icon: CircleCheck, color: "text-primary" },
  action: { label: "Needs action", icon: CircleDot, color: "text-danger" },
  review: { label: "Confirm manually", icon: Eye, color: "text-caution" },
};

function StepItem({
  step,
  number,
  report,
}: {
  step: OnboardingStep;
  number: number;
  report: Report;
}) {
  const { label, icon: Icon, color } = statuses[step.status];
  return (
    <li
      aria-label={`Step ${number}: ${step.title}`}
      className="rounded-lg border border-border bg-background p-4"
    >
      <div className="flex flex-wrap items-start gap-3">
        <span className="font-mono text-xs text-muted-foreground tabular-nums">
          {String(number).padStart(2, "0")}
        </span>
        <h4 className="min-w-0 flex-1 text-sm font-semibold break-words">
          {step.title}
        </h4>
        <span
          className={cn("inline-flex items-center gap-1 text-xs font-medium", color)}
        >
          <Icon size={14} aria-hidden /> {label}
        </span>
      </div>
      <p className="mt-2 text-sm leading-6 break-words text-muted-foreground">
        {step.detail}
      </p>
      {step.commands.length > 0 && (
        <ul aria-label={`Commands for ${step.title}`} className="mt-3 space-y-1">
          {step.commands.map((command) => (
            <li
              key={command}
              className="flex min-w-0 items-center justify-between gap-2 rounded-md border border-border bg-card px-3 py-1"
            >
              <code className="font-mono text-xs wrap-anywhere text-primary">
                {command}
              </code>
              <CopyButton text={command} label={`Copy ${command}`} />
            </li>
          ))}
        </ul>
      )}
      {step.finding_indexes.length > 0 && (
        <ul className="mt-3 space-y-1 text-xs">
          {step.finding_indexes.map((index) => {
            const finding = report.findings[index];
            return (
              <li
                key={index}
                className={cn(
                  "break-words",
                  finding.severity === "error" ? "text-danger" : "text-caution",
                )}
              >
                {finding.message}
              </li>
            );
          })}
        </ul>
      )}
      {step.sources.length > 0 && (
        <p className="mt-3 font-mono text-[11px] break-words text-muted-foreground">
          Source: {step.sources.join(", ")}
        </p>
      )}
    </li>
  );
}

export function OnboardingGuideView({ report }: { report: Report }) {
  const guide = report.onboarding;
  const pending = guide?.steps.filter((step) => step.status === "action").length;
  const numbers = new Map(
    Object.keys(phases)
      .flatMap((phase) => guide?.steps.filter((step) => step.phase === phase) ?? [])
      .map((step, index) => [step.id, index + 1]),
  );
  return (
    <section
      aria-labelledby="onboarding-heading"
      className="mt-8 rounded-xl border border-border bg-card p-4 sm:p-6"
    >
      <h2
        id="onboarding-heading"
        className="flex items-center gap-2 text-lg font-semibold"
      >
        <ClipboardList size={19} aria-hidden className="text-primary" />{" "}
        Onboarding guide
      </h2>
      <p className="mt-2 text-sm leading-6 text-muted-foreground">
        Follow the steps in order from the repository root. Commands come from
        the repository&apos;s files, and statuses reflect this machine.
        RepoDoctor never runs them.
      </p>
      {!guide ? (
        <p className="mt-4 text-sm text-muted-foreground">
          Update the local RepoDoctor CLI and rescan to get an onboarding guide.
        </p>
      ) : (
        <>
          <p role="status" className="mt-3 text-sm font-medium">
            {pending === 0
              ? "No steps need action on this machine."
              : `${pending} ${pending === 1 ? "step needs" : "steps need"} action on this machine.`}
          </p>
          {Object.entries(phases).map(([phase, title]) => {
            const steps = guide.steps.filter((step) => step.phase === phase);
            if (!steps.length) return null;
            return (
              <div key={phase} className="mt-5">
                <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                  {title}
                </h3>
                <ol aria-label={`${title} steps`} className="mt-2 space-y-2">
                  {steps.map((step) => (
                    <StepItem
                      key={step.id}
                      step={step}
                      number={numbers.get(step.id) ?? 0}
                      report={report}
                    />
                  ))}
                </ol>
              </div>
            );
          })}
          <p className="mt-5 text-xs text-muted-foreground">
            Export a shareable checklist with{" "}
            <code className="font-mono text-primary">
              repodoctor onboard --markdown
            </code>
            .
          </p>
        </>
      )}
    </section>
  );
}
