import { LiveWorkspace } from "@/components/live-workspace";
import { ReplayWorkspace } from "@/components/replay-workspace";

export default function Home() {
  return process.env.NEXT_PUBLIC_DEMO === "1" ? <ReplayWorkspace /> : <LiveWorkspace />;
}
