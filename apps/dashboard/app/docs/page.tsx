import type { Metadata } from "next";
import { ArrowRight, BookOpen } from "lucide-react";
import Link from "next/link";

import { CommandBlock } from "@/components/copy-button";
import { buttonVariants } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "Documentation",
  description:
    "Install RepoDoctor, run local scans, and configure diagnostics.",
};

const sections = [
  ["quick-start", "Quick start"],
  ["commands", "CLI commands"],
  ["configuration", "Configuration"],
  ["dashboard", "Local dashboard"],
  ["privacy", "Data and privacy"],
];

const commands = [
  [
    "repodoctor scan .",
    "Scan the current project and print a terminal report.",
  ],
  ["repodoctor explain .", "Show a recommended action for each finding."],
  [
    "repodoctor scan . --json > report.json",
    "Write the complete report to a JSON file.",
  ],
];

export default function DocsPage() {
  return (
    <main
      id="main"
      className="mx-auto grid max-w-6xl gap-8 px-5 py-10 sm:px-8 lg:grid-cols-[13rem_minmax(0,1fr)] lg:gap-12 lg:py-14"
    >
      <aside>
        <nav
          aria-label="On this page"
          className="rounded-lg border border-border bg-card p-4 lg:sticky lg:top-6 lg:border-0 lg:bg-transparent lg:p-0"
        >
          <h2 className="mb-3 text-xs font-semibold text-muted-foreground">
            On this page
          </h2>
          <ul className="flex flex-wrap gap-x-4 gap-y-1 lg:flex-col">
            {sections.map(([id, title]) => (
              <li key={id}>
                <a
                  href={`#${id}`}
                  className="block rounded py-1.5 text-sm text-muted-foreground hover:text-primary"
                >
                  {title}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      </aside>
      <article className="min-w-0 max-w-3xl">
        <header className="mb-10">
          <BookOpen size={22} className="mb-3 text-primary" aria-hidden />
          <h1 className="text-3xl font-semibold tracking-[-0.045em] sm:text-4xl">
            Documentation
          </h1>
          <p className="mt-3 text-base leading-7 text-muted-foreground">
            Install RepoDoctor and run your first local diagnosis.
          </p>
        </header>
        <div className="space-y-8 text-sm leading-7 text-muted-foreground [&_h2]:mb-2 [&_h2]:text-xl [&_h2]:font-semibold [&_h2]:tracking-tight [&_h2]:text-foreground [&_p]:mb-4 [&_section]:scroll-mt-8 [&_section]:border-t [&_section]:border-border [&_section]:pt-6">
          <section id="quick-start">
            <h2>Quick start</h2>
            <p>
              Use Python 3.11 or newer. Install from a RepoDoctor checkout, then
              pass the directory containing the project you want to scan.
            </p>
            <CommandBlock
              command={
                "git clone https://github.com/ElmehdiElkabia/repodoctor.git\ncd repodoctor\npython3 -m venv .venv\nsource .venv/bin/activate\npython -m pip install -e .\nrepodoctor scan /path/to/project"
              }
            />
            <p className="mt-3">
              On Windows PowerShell, activate the environment with{" "}
              <code className="text-foreground">
                .venv\Scripts\Activate.ps1
              </code>
              .
            </p>
          </section>
          <section id="commands">
            <h2>CLI commands</h2>
            <div className="space-y-3">
              {commands.map(([command, description]) => (
                <div key={command}>
                  <p className="mb-1!">{description}</p>
                  <CommandBlock command={command} />
                </div>
              ))}
            </div>
            <p className="mt-3">
              Exit codes are <code>0</code> for no errors, <code>1</code> for
              diagnostic errors, and <code>2</code> for invalid usage or an
              inaccessible target.
            </p>
          </section>
          <section id="configuration">
            <h2>Configuration</h2>
            <p>
              Use the target project’s{" "}
              <code className="text-foreground">pyproject.toml</code> to specify
              ports and Docker checks.
            </p>
            <CommandBlock
              command={"[tool.repodoctor]\nports = [3000, 8000]\ndocker = true"}
            />
            <p className="mt-3">
              In a standalone{" "}
              <code className="text-foreground">repodoctor.toml</code>, put the
              same fields at the top level. Set{" "}
              <code className="text-foreground">docker = false</code> to skip
              Docker if containers are optional.
            </p>
          </section>
          <section id="dashboard">
            <h2>Local dashboard</h2>
            <p>
              Build the frontend once from the RepoDoctor checkout with Node.js
              22.13+ or 24+. The Python command serves the export and the API on
              one loopback address.
            </p>
            <CommandBlock
              command={
                "python -m pip install -e '.[dashboard]'\nnpm --prefix apps/dashboard ci --ignore-scripts\nnpm --prefix apps/dashboard run build\nrepodoctor dashboard /path/to/project"
              }
            />
            <p className="mt-3">
              Open{" "}
              <a
                className="text-primary underline underline-offset-4"
                href="http://127.0.0.1:8765/dashboard/"
              >
                127.0.0.1:8765/dashboard/
              </a>{" "}
              and choose Run scan. Add{" "}
              <code className="text-foreground">--port</code> to change the
              listener.
            </p>
          </section>
          <section id="privacy">
            <h2>Data and privacy</h2>
            <p>
              The public sample uses simulated results. Local scans read static
              metadata and compare environment variable names. Reports can
              include local paths and names. Environment variable values stay
              private.
            </p>
            <Link
              href="/dashboard/"
              className={buttonVariants({ variant: "outline" })}
            >
              Open dashboard <ArrowRight aria-hidden />
            </Link>
          </section>
        </div>
      </article>
    </main>
  );
}
