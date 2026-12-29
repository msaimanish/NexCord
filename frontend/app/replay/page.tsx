import type { Metadata } from "next";
import { ReplayWorkspace } from "@/components/replay-workspace";

export const metadata: Metadata = { title: "NexCord: recorded runs" };

export default function ReplayPage() {
  return <ReplayWorkspace />;
}
