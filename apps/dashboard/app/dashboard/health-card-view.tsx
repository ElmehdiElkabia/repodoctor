"use client";

import { Download, HeartPulse } from "lucide-react";
import { useState } from "react";

import { CopyButton } from "@/components/copy-button";
import { LiveStatus } from "@/components/live-status";
import { Button } from "@/components/ui/button";
import { isRecord } from "@/lib/utils";

export type HealthCard = {
  card: { status: "healthy" | "warnings" | "failing"; summary: string };
  svg: string;
  badge: string;
  markdown: string;
};

export function isHealthCard(value: unknown): value is HealthCard {
  return (
    isRecord(value) &&
    isRecord(value.card) &&
    ["healthy", "warnings", "failing"].includes(String(value.card.status)) &&
    typeof value.card.summary === "string" &&
    typeof value.svg === "string" &&
    value.svg.startsWith("<svg") &&
    typeof value.badge === "string" &&
    value.badge.startsWith("<svg") &&
    typeof value.markdown === "string"
  );
}

function svgSource(svg: string) {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

function download(content: string, filename: string, type: string) {
  const link = document.createElement("a");
  const url = URL.createObjectURL(new Blob([content], { type }));
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function HealthCardView({ preset }: { preset?: HealthCard } = {}) {
  const [health, setHealth] = useState<HealthCard | undefined>(preset);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function create() {
    setLoading(true);
    setError("");
    try {
      const response = await fetch("/api/health-card", {
        method: "POST",
        cache: "no-store",
        redirect: "error",
      });
      if (response.status === 409)
        throw new Error("A scan is already running. Try again shortly.");
      if (!response.ok)
        throw new Error("The local health card could not be created.");
      const result: unknown = await response.json();
      if (!isHealthCard(result))
        throw new Error("The local API returned an invalid health card.");
      setHealth(result);
    } catch (failure) {
      setError(
        failure instanceof Error ? failure.message : "Could not create the card.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <section
      aria-labelledby="health-card-heading"
      className="mt-8 rounded-xl border border-border bg-card p-4 sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2
          id="health-card-heading"
          className="flex items-center gap-2 text-lg font-semibold"
        >
          <HeartPulse size={19} aria-hidden className="text-primary" /> Health
          card
        </h2>
        {!preset && (
          <Button variant="outline" disabled={loading} onClick={create}>
            {loading ? "Scanning…" : health ? "Refresh card" : "Create health card"}
          </Button>
        )}
      </div>
      <p className="mt-2 text-sm leading-6 text-muted-foreground">
        Share setup health in a README or pull request. Cards contain overall
        status, counts, and check statuses only, without paths, package or
        variable names, values, or finding messages.
      </p>
      <LiveStatus
        message={
          loading
            ? "Creating the health card…"
            : health
              ? `Health card ready. Setup health: ${health.card.summary}.`
              : ""
        }
      />
      {error && (
        <p role="alert" className="mt-3 text-sm text-danger">
          {error}
        </p>
      )}
      {health && (
        <div className="mt-5 space-y-5">
          <p className="text-sm font-medium">
            Setup health: {health.card.summary}
          </p>
          <div className="overflow-x-auto rounded-lg border border-border bg-[#f6f8fa] p-4">
            {/* eslint-disable-next-line @next/next/no-img-element -- local SVG data */}
            <img src={svgSource(health.badge)} alt={`Badge: setup ${health.card.summary}`} />
            {/* eslint-disable-next-line @next/next/no-img-element -- local SVG data */}
            <img
              className="mt-4 max-w-full"
              src={svgSource(health.svg)}
              alt={`Health card: ${health.card.summary}`}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              onClick={() =>
                download(health.svg, "repodoctor-health.svg", "image/svg+xml")
              }
            >
              <Download size={15} aria-hidden /> Download card SVG
            </Button>
            <Button
              variant="outline"
              onClick={() =>
                download(health.badge, "repodoctor-badge.svg", "image/svg+xml")
              }
            >
              <Download size={15} aria-hidden /> Download badge SVG
            </Button>
          </div>
          <div className="flex min-w-0 items-start justify-between gap-2 rounded-lg border border-border bg-background p-3">
            <pre
              aria-label="Health card Markdown"
              className="min-w-0 overflow-x-auto font-mono text-xs text-muted-foreground"
            >
              {health.markdown}
            </pre>
            <CopyButton text={health.markdown} label="Copy health card Markdown" />
          </div>
        </div>
      )}
    </section>
  );
}
