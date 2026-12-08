import type { Metadata } from "next";
import { Dashboard } from "./report-view";

export const metadata: Metadata = {
  title: "Diagnostic dashboard",
  description: "View the results of a local RepoDoctor scan.",
};

export default function DashboardPage() {
  return <Dashboard />;
}
