"use client";

import { useState } from "react";
import { VoiceButton } from "./voice-button";

type Props = {
  eventName: string;
  /** Null when the incident is closed, so only the whole event can be asked about. */
  incidentOpen: boolean;
  busy: boolean;
  draft: string;
  onDraft: (text: string) => void;
  onAsk: (text: string, wholeEvent: boolean) => void;
  onVoice: (text: string, wholeEvent: boolean) => void;
};

export function Composer({ eventName, incidentOpen, busy, draft, onDraft, onAsk, onVoice }: Props) {
  const [wide, setWide] = useState(false);
  const wholeEvent = wide || !incidentOpen;
  return (
    <form
      className="border-t border-zinc-800 px-5 py-4 sm:px-8"
      onSubmit={(event) => {
        event.preventDefault();
        if (draft.trim() && !busy) onAsk(draft.trim(), wholeEvent);
      }}
    >
      <div className="flex items-center gap-2 rounded-xl border border-zinc-700 bg-zinc-900 p-1.5 focus-within:border-zinc-400">
        <input
          value={draft}
          onChange={(event) => onDraft(event.target.value)}
          aria-label="Ask NexCord"
          placeholder="Ask in your own words"
          maxLength={2000}
          className="min-w-0 flex-1 bg-transparent px-3 py-2 text-base text-white outline-none placeholder:text-zinc-400"
        />
        <VoiceButton disabled={busy} onTranscript={(text) => onVoice(text, wholeEvent)} />
        <button type="submit" disabled={busy || !draft.trim()} className="rounded-lg bg-white px-4 py-2 font-medium text-black hover:bg-zinc-200 disabled:bg-zinc-700 disabled:text-zinc-300">
          Ask
        </button>
      </div>
      <label className="mt-2.5 flex w-fit items-center gap-2 text-sm text-zinc-400">
        <input type="checkbox" checked={wholeEvent} disabled={!incidentOpen} onChange={(event) => setWide(event.target.checked)} className="size-4 accent-white" />
        Look at everything open at {eventName}, not only this incident
      </label>
    </form>
  );
}
