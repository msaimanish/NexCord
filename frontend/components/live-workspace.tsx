"use client";

import { liveSource } from "@/lib/live";
import { Workspace } from "./workspace";

export function LiveWorkspace() {
  return <Workspace source={liveSource} />;
}
