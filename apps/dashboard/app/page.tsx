import {
  ArrowDown,
  ArrowRight,
  Box,
  Cable,
  ShieldCheck,
  TerminalSquare,
  Variable,
} from "lucide-react";
import Link from "next/link";

import { TerminalDemo } from "@/components/terminal-demo";
import { buttonVariants } from "@/components/ui/button";

const checks = [
  {
    icon: TerminalSquare,
    title: "Runtime versions",
    description: "Compare Python and Node.js with your project’s requirements.",
  },
  {
    icon: Box,
    title: "Dependencies",
    description: "Find missing direct dependencies in your local environment.",
  },
  {
    icon: Variable,
    title: "Environment variables",
    description: "See which names are missing. Values stay private.",
  },
  {
    icon: Cable,
    title: "Ports and Docker",
    description: "Find occupied ports and check the local Docker daemon.",
  },
];

export default function Home() {
  return (
    <main id="main">
      <section className="relative isolate border-b border-border">
        <div
          aria-hidden
          className="hero-grid pointer-events-none absolute inset-0 -z-10"
        />
        <div className="mx-auto grid max-w-7xl gap-10 px-5 py-14 sm:px-8 sm:py-18 lg:grid-cols-[0.94fr_1fr] lg:gap-14 lg:py-24 xl:py-26">
          <div className="self-center">
            <p className="mb-5 inline-flex items-center gap-2 font-mono text-[11px] font-medium tracking-[0.15em] text-primary uppercase">
              <ShieldCheck size={15} aria-hidden /> Open source · Local-first
            </p>
            <h1 className="max-w-2xl text-[clamp(2.65rem,5.1vw,5rem)] leading-[1.02] font-semibold tracking-[-0.061em] text-balance">
              Find what’s blocking{" "}
              <span className="text-primary">your setup.</span>
            </h1>
            <p className="mt-6 max-w-md text-base leading-7 text-muted-foreground sm:text-lg sm:leading-8">
              Diagnose broken Python and Node.js environments, then get a clear
              next step for every issue.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                href="/docs/#quick-start"
                className={buttonVariants({ size: "large" })}
              >
                Get started <ArrowRight aria-hidden />
              </Link>
              <Link
                href="/dashboard/"
                className={buttonVariants({
                  variant: "outline",
                  size: "large",
                })}
              >
                Open dashboard
              </Link>
            </div>
          </div>
          <TerminalDemo />
        </div>
      </section>

      <section
        aria-labelledby="checks-title"
        className="mx-auto max-w-7xl px-5 pt-10 pb-15 sm:px-8 sm:pt-12"
      >
        <h2
          id="checks-title"
          className="mb-5 flex items-center gap-2 text-sm font-medium text-muted-foreground"
        >
          <ArrowDown size={14} aria-hidden /> What RepoDoctor checks
        </h2>
        <ul className="grid overflow-hidden rounded-xl border border-border sm:grid-cols-2 lg:grid-cols-4">
          {checks.map(({ icon: Icon, title, description }) => (
            <li
              key={title}
              className="border-b border-border bg-card/55 p-5 last:border-b-0 sm:border-r sm:nth-[2n]:border-r-0 sm:nth-last-[-n+2]:border-b-0 lg:border-r lg:border-b-0 lg:nth-[2n]:border-r lg:last:border-r-0"
            >
              <Icon size={19} className="mb-3 text-primary" aria-hidden />
              <h3 className="text-sm font-semibold">{title}</h3>
              <p className="mt-1.5 text-sm leading-6 text-muted-foreground">
                {description}
              </p>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
