"use client";

import { useState } from "react";
import recording from "@/lib/recording.json";
import { replaySource, type Recording } from "@/lib/replay";
import { Workspace } from "./workspace";

export function ReplayWorkspace() {
  const [take, setTake] = useState(() => ({ key: 0, source: replaySource(recording as unknown as Recording) }));
  return (
    <Workspace
      key={take.key}
      source={take.source}
      onRestart={() => setTake({ key: take.key + 1, source: replaySource(recording as unknown as Recording) })}
    />
  );
}
