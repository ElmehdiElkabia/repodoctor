import type { Metadata } from "next";

import { SnapshotComparison } from "./snapshot-comparison";

export const metadata: Metadata = {
  title: "Compare environments",
  description: "Compare two RepoDoctor environment snapshots.",
};

export default function ComparePage() {
  return <SnapshotComparison />;
}
