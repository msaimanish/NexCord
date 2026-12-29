export type Heard =
  | { kind: "reject" }
  | { kind: "wants-approval" }
  | { kind: "request"; text: string }
  | { kind: "unclear"; text: string };

const REFUSAL = /^(no|nope|never|reject|decline|refuse|deny|cancel|stop|wait|hold on|hold off|don't|do not)\b/;
const NEGATION = /\b(no|not|don't|do not|never|cannot|can't)\b/;
const GO = /\b(yes|yeah|yep|approve|approved|go ahead|go for it|do it|execute|run it|confirm|proceed|accept|okay|ok)\b/;

/**
 * What an operator meant. While a plan is waiting, voice can say no but never yes:
 * a misheard word must not be able to change a live event.
 */
export function interpret(transcript: string, planIsWaiting: boolean): Heard {
  const text = transcript.trim();
  if (!planIsWaiting) return { kind: "request", text };

  const words = text.toLowerCase().replace(/[’`]/g, "'");
  if (words.split(/\s+/).length > 8) return { kind: "unclear", text };
  if (REFUSAL.test(words) || (NEGATION.test(words) && GO.test(words))) return { kind: "reject" };
  if (GO.test(words)) return { kind: "wants-approval" };
  return { kind: "unclear", text };
}
