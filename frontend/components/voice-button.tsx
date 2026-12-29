"use client";

import { useEffect, useRef, useState } from "react";

interface Recognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
}
type VoiceWindow = Window & { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };

const PROBLEMS: Record<string, string> = {
  "not-allowed": "Allow the microphone for this page, then try again.",
  "no-speech": "Nothing heard. Try again.",
  "audio-capture": "No microphone found.",
  network: "Your browser's speech service is unreachable. Type instead.",
};

export function VoiceButton({ disabled, onTranscript }: { disabled: boolean; onTranscript: (text: string) => void }) {
  const recognition = useRef<Recognition | null>(null);
  const [listening, setListening] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => () => recognition.current?.abort(), []);

  function start() {
    setProblem(null);
    const { SpeechRecognition, webkitSpeechRecognition } = window as VoiceWindow;
    const Api = SpeechRecognition ?? webkitSpeechRecognition;
    if (!Api) {
      setProblem("This browser cannot listen. Type instead.");
      return;
    }
    const session = new Api();
    session.lang = "en-IN";
    session.continuous = false;
    session.interimResults = false;
    session.onresult = (event) => {
      const text = Array.from(event.results, (item) => item[0].transcript).join(" ").trim();
      if (text) onTranscript(text);
    };
    session.onerror = (event) => setProblem(PROBLEMS[event.error] ?? "Voice stopped working. Type instead.");
    session.onend = () => setListening(false);
    recognition.current = session;
    try {
      session.start();
      setListening(true);
    } catch {
      setProblem("The microphone could not start. Type instead.");
    }
  }

  return (
    <span className="relative flex items-center">
      {(problem || listening) && (
        <span role="status" className="absolute right-0 bottom-full mb-4 w-max max-w-64 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-200">
          {problem ?? "Listening"}
        </span>
      )}
      <button
        type="button"
        disabled={disabled}
        aria-label={listening ? "Stop listening" : "Speak"}
        onClick={listening ? () => recognition.current?.stop() : start}
        className={`rounded-lg p-2.5 disabled:opacity-40 ${listening ? "bg-red-500 text-white" : "text-zinc-300 hover:bg-zinc-800 hover:text-white"}`}
      >
        <svg viewBox="0 0 20 20" aria-hidden className="size-5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
          <rect x="7" y="2.5" width="6" height="9.5" rx="3" />
          <path d="M4 9.5a6 6 0 0 0 12 0M10 15.5v2.5" />
        </svg>
      </button>
    </span>
  );
}
