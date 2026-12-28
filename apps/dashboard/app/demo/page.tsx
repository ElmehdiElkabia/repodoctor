import type { Metadata } from "next";

import { DemoView } from "./demo-view";

export const metadata: Metadata = {
  title: "Interactive demo",
  description:
    "Explore RepoDoctor's dashboard with saved reports from its example projects. Nothing on this page scans your machine.",
};

export default function DemoPage() {
  return <DemoView />;
}
