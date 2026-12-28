"use client";

import { ArrowUpRight, Github, Terminal } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

const repositoryUrl = "https://github.com/ElmehdiElkabia/repodoctor";

export function SiteNav() {
  const path = usePathname().replace(/\/$/, "");
  return (
    <header className="border-b border-border">
      <div className="mx-auto flex min-h-16 max-w-7xl flex-wrap items-center justify-between gap-x-5 gap-y-2 px-5 py-3 sm:px-8">
        <Link
          href="/"
          className="flex items-center gap-2.5 font-semibold tracking-tight"
        >
          <span className="grid size-8 place-items-center rounded-[8px] border border-primary/25 bg-primary/10 text-primary">
            <Terminal size={16} aria-hidden />
          </span>
          RepoDoctor
        </Link>
        <nav
          aria-label="Main navigation"
          className="order-last flex w-full flex-wrap items-center gap-1 sm:order-none sm:w-auto"
        >
          {[
            { href: "/", label: "Home" },
            { href: "/demo/", label: "Demo" },
            { href: "/dashboard/", label: "Dashboard" },
            { href: "/dashboard/compare/", label: "Compare" },
            { href: "/dashboard/history/", label: "History" },
            { href: "/docs/", label: "Docs" },
          ].map(({ href, label }) => {
            const active = path === href.replace(/\/$/, "");
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "rounded-md px-3 py-2 text-sm transition-colors hover:bg-muted hover:text-foreground",
                  active ? "text-foreground" : "text-muted-foreground",
                )}
              >
                {label}
              </Link>
            );
          })}
        </nav>
        <a
          href={repositoryUrl}
          className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
        >
          <Github size={15} aria-hidden />
          GitHub
          <ArrowUpRight size={13} className="hidden sm:block" aria-hidden />
        </a>
      </div>
    </header>
  );
}
