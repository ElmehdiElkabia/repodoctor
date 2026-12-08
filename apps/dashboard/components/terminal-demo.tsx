"use client";

import { RotateCcw, Terminal } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const sample = {
  Scan: {
    command: "repodoctor scan .",
    output: [
      ["muted", "Checking ./acme-web · Node.js"],
      ["primary", "PASS  Node.js runtime"],
      ["primary", "PASS  Node.js dependencies"],
      ["danger", "FAIL  DATABASE_URL is missing"],
      ["caution", "WARN  Could not check TCP port 80"],
    ],
  },
  Explain: {
    command: "repodoctor explain .",
    output: [
      ["danger", "FAIL  DATABASE_URL is missing"],
      ["foreground", "      Set DATABASE_URL in your shell or .env."],
      ["muted", "      Source: .env.example"],
      ["caution", "WARN  Could not check TCP port 80"],
      ["foreground", "      Check permissions and port reservations."],
    ],
  },
  JSON: {
    command: "repodoctor scan . --json",
    output: [
      ["foreground", '{ "projects": ["node"], "findings": ['],
      ["danger", '  { "code": "missing-env", "severity": "error" },'],
      ["caution", '  { "code": "port-unavailable",'],
      ["caution", '    "severity": "warning" }'],
      ["foreground", "] }"],
    ],
  },
} as const;

const modes = ["Scan", "Explain", "JSON"] as const;
const tone = {
  muted: "text-muted-foreground",
  foreground: "text-foreground",
  primary: "text-primary",
  caution: "text-caution",
  danger: "text-danger",
};

export function TerminalDemo() {
  const [mode, setMode] = useState<(typeof modes)[number]>("Scan");
  const [replay, setReplay] = useState(0);
  const reduceMotion = useReducedMotion();
  const terminal = sample[mode];

  return (
    <section
      aria-label="Interactive sample terminal"
      className="min-w-0 self-center overflow-hidden rounded-xl border border-[#303633] bg-[#101212] shadow-[0_22px_80px_-42px_#000]"
    >
      <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-3.5 sm:px-5">
        <span className="flex items-center gap-2 font-mono text-xs text-muted-foreground">
          <Terminal size={15} aria-hidden /> acme-web
        </span>
        <span className="rounded border border-primary/20 bg-primary/8 px-2 py-1 font-mono text-[11px] text-primary">
          Sample data
        </span>
      </div>
      <div className="flex items-center justify-between gap-2 border-b border-border bg-card px-3 py-2 sm:px-4">
        <div
          role="group"
          aria-label="Sample commands"
          className="flex flex-wrap items-center gap-1"
        >
          {modes.map((item) => (
            <button
              key={item}
              type="button"
              aria-pressed={item === mode}
              onClick={() => setMode(item)}
              className={cn(
                "rounded-md px-3 py-1.5 font-mono text-xs focus-visible:outline-2 focus-visible:outline-ring",
                item === mode
                  ? "bg-muted text-foreground"
                  : "text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              {item}
            </button>
          ))}
        </div>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Replay sample"
          onClick={() => setReplay((count) => count + 1)}
        >
          <RotateCcw aria-hidden />
        </Button>
      </div>
      <motion.div
        key={`${mode}-${replay}`}
        initial={
          reduceMotion || (replay === 0 && mode === "Scan")
            ? false
            : { opacity: 0.65, y: 3 }
        }
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.22 }}
        aria-live="polite"
        className="min-h-58 px-4 py-5 font-mono text-[11px] leading-6 sm:px-6 sm:text-xs"
      >
        <p className="mb-3 text-foreground">
          <span className="mr-2 text-primary">$</span>
          {terminal.command}
        </p>
        {terminal.output.map(([color, line]) => (
          <p
            key={line}
            className={cn("whitespace-pre-wrap wrap-anywhere", tone[color])}
          >
            {line}
          </p>
        ))}
      </motion.div>
      <div className="flex items-center gap-2 border-t border-border px-4 py-2.5 font-mono text-[11px] text-muted-foreground sm:px-5">
        <span aria-hidden className="size-1.5 rounded-full bg-primary" />
        Simulated output
      </div>
    </section>
  );
}
