import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { useAIStatus, useLiteAsk } from "../../hooks/useAssistant";
import { useLiteAskSuggestions, useTeamContact } from "../../hooks/useLite";
import { liteMoney } from "../../lib/liteMoney";
import type { AskProposal } from "../../types/api";
import AskTeamButton from "../../components/lite/AskTeamButton";
import AIText from "../../components/ai/AIText";

interface Turn {
  question: string;
  input: "text" | "voice";
  done: boolean;
  answer?: string | null;
  links?: { label: string; path: string }[];
  proposal?: AskProposal | null;
  fallback?: boolean;
  error?: string;
}

// The browser's speech recognition (Chrome, Edge, Safari); absent in Firefox,
// where the Speak button is hidden. On iPad the keyboard's dictation works too.
type Recognition = {
  lang: string;
  interimResults: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null;
  onerror: (() => void) | null;
  start: () => void;
  stop: () => void;
};
const SpeechRecognitionCtor: (new () => Recognition) | undefined =
  typeof window === "undefined"
    ? undefined
    : ((window as unknown as Record<string, unknown>).SpeechRecognition ??
        (window as unknown as Record<string, unknown>).webkitSpeechRecognition) as (new () => Recognition) | undefined;

const PROPOSAL_TITLE: Record<AskProposal["kind"], (p: AskProposal) => string> = {
  bid: (p) => `Bid ${liteMoney(p.amount)} for ${p.player}`,
  counter: (p) => `Counter at ${liteMoney(p.amount)} for ${p.player}`,
  accept: (p) => `Accept ${liteMoney(p.amount)} for ${p.player}`,
  reject: (p) => `Say no to the offer for ${p.player}`,
};

const SOLID = "bg-accent text-on-accent";
const OUTLINED = "bg-surface text-text ring-1 ring-border hover:ring-accent";

/**
 * Ask anything (docs/feature_spec/lite-mode README "Screen 4", L5). Questions
 * go to `/ai/ask` with `lite: true`: short answers, shortcut buttons, and a
 * `proposal` the server has already checked, which opens the action card
 * (nothing is sent until the user confirms there, ADR 0006).
 */
export default function LiteAskPage() {
  const navigate = useNavigate();
  const { data: status } = useAIStatus();
  const { data: suggestions } = useLiteAskSuggestions();
  const ask = useLiteAsk();
  const [text, setText] = useState("");
  const contactLabel = useTeamContact().data?.label ?? "your team";
  const [thread, setThread] = useState<Turn[]>([]);
  const [listening, setListening] = useState(false);
  const recognition = useRef<Recognition | null>(null);

  // One solid button at a time: the newest answer's next step, or Ask when it
  // has none.
  const newest = thread[0];
  const answerLeads = !!newest?.done && !newest.error
    && !!(newest.proposal || newest.links?.length || newest.fallback || !newest.answer);

  useEffect(() => () => {
    recognition.current?.stop();
  }, []);

  function send(question: string, input: "text" | "voice" = "text") {
    const q = question.trim();
    if (q.length < 3 || ask.isPending) return;
    setText("");
    setThread((t) => [{ question: q, input, done: false }, ...t]);
    const settle = (patch: Partial<Turn>) =>
      setThread((t) => t.map((turn, i) => (i === 0 ? { ...turn, ...patch, done: true } : turn)));
    ask.mutate(
      { question: q, input },
      {
        onSuccess: (r) => settle({ answer: r.answer, links: r.links, proposal: r.proposal, fallback: r.fallback }),
        onError: (e) => {
          const limited = (e as { response?: { status?: number } }).response?.status === 429;
          settle(limited
            ? { error: "You've asked a lot of questions this hour. Try again in a little while." }
            : { fallback: true, links: [{ label: "Buy a player", path: "/lite/buy" }, { label: "Answer offers", path: "/lite/offers" }] });
        },
      },
    );
  }

  function toggleVoice() {
    if (!SpeechRecognitionCtor) return;
    if (listening) {
      recognition.current?.stop();
      return;
    }
    const r = new SpeechRecognitionCtor();
    r.lang = "en-GB";
    r.interimResults = false;
    r.onresult = (e) => {
      const said = e.results[0]?.[0]?.transcript ?? "";
      // P3.2: populate the box so the user reviews dictated text before tapping Ask.
      setText(said);
    };
    r.onend = () => setListening(false);
    r.onerror = () => setListening(false);
    recognition.current = r;
    setListening(true);
    r.start();
  }

  if (status && !status.available) {
    return (
      <div className="space-y-4">
        <h1 className="text-lite-title-lg font-extrabold text-text">Ask anything</h1>
        <p className="text-lite-section text-text-secondary">The assistant isn&rsquo;t available right now.</p>
        <Link to="/lite" className="text-lite-body font-bold text-accent">Back to home →</Link>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-lite-title font-extrabold tracking-[-0.02em] text-text sm:text-lite-title-lg">Ask anything</h1>
        <p className="mt-1 text-lite-caption text-text-muted">
          Answers are generated by an external AI model using your club&rsquo;s transfer context. Nothing is sent automatically.
        </p>
      </div>
      <form
        onSubmit={(e) => { e.preventDefault(); send(text); }}
        className="flex min-h-[4.25rem] flex-wrap items-center gap-3 bg-surface px-4 py-2 ring-2 ring-accent-ring"
      >
        <input
          value={text}
          onChange={(e) => {
            setText(e.target.value);
          }}
          placeholder={SpeechRecognitionCtor ? "Type or tap the microphone to speak" : "Ask a question in your own words"}
          aria-label="Your question"
          className="min-w-0 flex-1 bg-transparent py-3 text-lite-section text-text placeholder-text-muted focus:outline-none"
        />
        {SpeechRecognitionCtor && (
          <button
            type="button"
            onClick={toggleVoice}
            aria-pressed={listening}
            className={`flex min-h-[3.25rem] items-center gap-2 rounded-xl px-4 text-lite-body font-bold ${
              listening ? "bg-ink text-white dark:bg-text dark:text-surface" : "bg-surface-inset text-text"
            }`}
          >
            {listening ? (
              <><span className="h-2.5 w-2.5 animate-pulse bg-white motion-reduce:animate-none" aria-hidden="true" /> Listening…</>
            ) : (
              <>🎙 Speak</>
            )}
          </button>
        )}
        <button
          type="submit"
          disabled={text.trim().length < 3 || ask.isPending}
          className={`min-h-[3.25rem] rounded-xl px-6 text-lite-body font-bold disabled:opacity-50 ${answerLeads ? OUTLINED : SOLID}`}
        >
          Ask
        </button>
      </form>

      {thread.length === 0 && suggestions && suggestions.suggestions.length > 0 && (
        <div>
          <p className="mb-3 text-lite-body text-text-muted">Or tap a question</p>
          <div className="grid gap-3 sm:grid-cols-2">
            {suggestions.suggestions.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => send(s)}
                className="min-h-[4.75rem] bg-surface px-5 text-left text-lite-section font-semibold text-text ring-1 ring-border hover:ring-2 hover:ring-accent focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              >
                {s}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="flex flex-col gap-5">
        {thread.map((turn, i) => (
          <div key={thread.length - i} className="flex flex-col gap-3">
            <p className="max-w-[85%] self-end bg-ink px-5 py-3 text-lite-body font-semibold text-white dark:bg-surface-inset dark:text-text">
              {turn.input === "voice" && <span className="mr-1" aria-label="Spoken">🎙</span>}
              {turn.input === "voice" ? `“${turn.question}”` : turn.question}
            </p>
            {!turn.done ? (
              <div className="animate-pulse space-y-2 bg-surface px-6 py-5 ring-1 ring-border motion-reduce:animate-none">
                <div className="h-4 w-3/4 rounded bg-surface-inset" />
                <div className="h-4 w-1/2 rounded bg-surface-inset" />
                <div className="h-4 w-2/3 rounded bg-surface-inset" />
              </div>
            ) : (
              <div className="bg-surface px-6 py-5 ring-1 ring-border">
                <p className="text-lite-section leading-normal text-text">
                  {turn.error ?? (turn.fallback || !turn.answer
                    ? `I don't have an answer for that yet. These might help, or I can pass the question to ${contactLabel}.`
                    : <AIText>{turn.answer}</AIText>)}
                </p>

                {turn.proposal && (
                  <div className="mt-4 bg-accent-bg px-5 py-4 ring-1 ring-accent-ring">
                    <p className="text-lite-caption font-semibold text-text-secondary">Ready to check · nothing sent yet</p>
                    <p className="mt-1 text-lite-section font-extrabold text-text">{PROPOSAL_TITLE[turn.proposal.kind](turn.proposal)}</p>
                    {turn.proposal.club && <p className="text-lite-body text-text-secondary">{turn.proposal.kind === "bid" ? "To" : "With"} {turn.proposal.club}</p>}
                    <button
                      type="button"
                      onClick={() => navigate(turn.proposal!.card_path)}
                      className={`mt-3 min-h-[3.25rem] px-5 text-lite-body font-bold ${i === 0 ? SOLID : OUTLINED}`}
                    >
                      Check and confirm →
                    </button>
                  </div>
                )}

                {turn.links && turn.links.length > 0 && (
                  <div className="mt-4 flex flex-wrap gap-3">
                    {turn.links.map((l, j) => (
                      <button
                        key={l.path}
                        type="button"
                        onClick={() => navigate(l.path)}
                        className={`min-h-[3.25rem] px-5 text-lite-body font-bold ${
                          i === 0 && j === 0 && !turn.proposal ? SOLID : OUTLINED
                        }`}
                      >
                        {l.label} →
                      </button>
                    ))}
                  </div>
                )}
                {!turn.error && (turn.fallback || !turn.answer) && (
                  <AskTeamButton
                    subject={{ type: "general" }}
                    verb="Send to"
                    sendNow
                    draft={turn.question}
                    className={`mt-3 min-h-[3.25rem] px-5 text-lite-body font-bold ${i === 0 && !turn.links?.length ? SOLID : OUTLINED}`}
                  />
                )}
                {!turn.error && !turn.fallback && turn.answer && (
                  <p className="mt-4 flex flex-wrap items-center gap-x-3 text-lite-caption text-text-muted">
                    <span>✓ Based on your club&rsquo;s own data on TransferEx, as of now.</span>
                    <AskTeamButton
                      subject={{ type: "general" }}
                      suffix=" to check first →"
                      draft={`Can you check this? I asked: "${turn.question}" and was told: "${turn.answer}"`}
                      className="text-lite-caption font-bold text-accent"
                    />
                  </p>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
