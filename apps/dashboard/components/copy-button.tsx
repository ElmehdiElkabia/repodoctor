"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";

export function CopyButton({
  text,
  label = "Copy command",
}: {
  text: string;
  label?: string;
}) {
  const [status, setStatus] = useState<"idle" | "copied" | "error">("idle");

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setStatus("copied");
    } catch {
      setStatus("error");
    }
  }

  return (
    <span className="inline-flex items-center gap-1">
      <Button
        variant="ghost"
        size="icon"
        aria-label={label}
        title={status === "copied" ? "Copied" : label}
        onClick={copy}
      >
        {status === "copied" ? (
          <Check className="text-primary" aria-hidden />
        ) : (
          <Copy aria-hidden />
        )}
      </Button>
      <span
        role="status"
        className={status === "error" ? "text-xs text-caution" : "sr-only"}
      >
        {status === "copied"
          ? "Copied to clipboard"
          : status === "error"
            ? "Select the command to copy it."
            : ""}
      </span>
    </span>
  );
}

export function CommandBlock({ command }: { command: string }) {
  return (
    <div className="flex items-start justify-between gap-2 rounded-lg border border-border bg-card px-3.5 py-2">
      <pre className="my-1.5 min-w-0 overflow-x-auto font-mono text-xs leading-5 text-foreground/90">
        <code>{command}</code>
      </pre>
      <CopyButton text={command} />
    </div>
  );
}
