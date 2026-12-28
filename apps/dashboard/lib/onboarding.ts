import { isRecord } from "./utils";

export const phases = {
  runtime: "Runtimes",
  dependencies: "Dependencies",
  configuration: "Configuration",
  services: "Services",
  verification: "Verification",
  follow_up: "Follow-up",
} as const;

export type Phase = keyof typeof phases;
export type StepStatus = "done" | "action" | "review";

export type OnboardingStep = {
  id: string;
  phase: Phase;
  title: string;
  status: StepStatus;
  detail: string;
  commands: string[];
  sources: string[];
  finding_indexes: number[];
};

export type OnboardingGuide = { steps: OnboardingStep[] };

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

export function isOnboardingGuide(
  value: unknown,
  findingCount: number,
): value is OnboardingGuide {
  if (!isRecord(value) || !Array.isArray(value.steps)) return false;
  const ids = new Set<string>();
  return value.steps.every((step: unknown) => {
    if (
      !isRecord(step) ||
      typeof step.id !== "string" ||
      ids.has(step.id) ||
      typeof step.phase !== "string" ||
      !Object.hasOwn(phases, step.phase) ||
      typeof step.title !== "string" ||
      (step.status !== "done" &&
        step.status !== "action" &&
        step.status !== "review") ||
      typeof step.detail !== "string" ||
      !isStringArray(step.commands) ||
      !isStringArray(step.sources) ||
      !Array.isArray(step.finding_indexes) ||
      !step.finding_indexes.every(
        (index: unknown) =>
          typeof index === "number" &&
          Number.isInteger(index) &&
          index >= 0 &&
          index < findingCount,
      )
    )
      return false;
    ids.add(step.id);
    return true;
  });
}
