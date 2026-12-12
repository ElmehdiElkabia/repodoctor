import type { Metadata } from "next";

import { EnvironmentTimeline } from "./environment-timeline";

export const metadata: Metadata = {
  title: "Environment history",
  description: "Find changes between local environment checkpoints.",
};

export default function HistoryPage() {
  return <EnvironmentTimeline />;
}
