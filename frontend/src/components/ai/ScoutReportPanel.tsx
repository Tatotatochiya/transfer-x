import { useStreamingSquadAnalysis } from "../../hooks/useStreamingSquadAnalysis";
import type { RecommendedProfile } from "../../types/api";
import Badge from "../ui/Badge";
import Spinner from "../ui/Spinner";

const priorityVariant: Record<string, "warning" | "neutral"> = {
  high: "warning",
  medium: "neutral",
  low: "neutral",
};

export function ScoutReportPanel() {
  const { state, streamText, result, error, start } = useStreamingSquadAnalysis();

  const isIdle = state === "idle";
  const isStreaming = state === "streaming";
  const isDone = state === "done";

  return (
    <div className="rounded-xl bg-surface ring-1 ring-border">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-4 border-b border-rule">
        <div className="flex items-center gap-2">
          <span className="text-body font-semibold text-text">Scout report</span>
          {isDone && <span className="text-small text-text-muted">Written by AI</span>}
          {result?.cached && <Badge variant="neutral">cached</Badge>}
        </div>
        <button
          onClick={() => start(isDone)}
          disabled={isStreaming}
          className="flex items-center gap-1.5 rounded-lg bg-surface px-3 py-1.5 text-caption font-semibold text-text-secondary ring-1 ring-input-border hover:bg-surface-inset disabled:opacity-50 transition-colors"
        >
          {isStreaming && <Spinner size="sm" />}
          {isDone ? "Refresh" : "Generate"}
        </button>
      </div>

      {/* Idle state */}
      {isIdle && (
        <p className="px-5 py-6 text-small text-text-muted">
          The AI reads your squad and writes up its gaps, risks and transfer needs.
        </p>
      )}

      {/* Streaming: show live text */}
      {isStreaming && (
        <div className="px-5 py-4">
          <div className="flex items-center gap-2 mb-3 text-caption text-text-muted">
            <Spinner size="sm" />
            Analysing squad…
          </div>
          {streamText && (
            <pre className="text-caption text-text-muted whitespace-pre-wrap font-mono leading-relaxed max-h-48 overflow-y-auto">
              {streamText}
              <span className="animate-pulse">▌</span>
            </pre>
          )}
        </div>
      )}

      {/* Error */}
      {error && (
        <p className="px-5 py-4 text-body text-danger-text">{error}</p>
      )}

      {/* Done: structured report */}
      {isDone && result && (
        <div className="divide-y divide-rule-faint">
          <div className="px-5 py-4">
            <p className="text-body text-text-secondary leading-relaxed">{result.summary}</p>
          </div>

          {result.positional_gaps.length > 0 && (
            <ReportSection title="Positional gaps">
              <BulletList items={result.positional_gaps} />
            </ReportSection>
          )}

          {result.age_risks.length > 0 && (
            <ReportSection title="Age risks">
              <BulletList items={result.age_risks} />
            </ReportSection>
          )}

          {result.contract_risks.length > 0 && (
            <ReportSection title="Contract risks">
              <BulletList items={result.contract_risks} />
            </ReportSection>
          )}

          {result.recommended_profiles.length > 0 && (
            <ReportSection title="Players to look for">
              <ul className="mt-2 space-y-2">
                {result.recommended_profiles.map((p: RecommendedProfile, i: number) => (
                  <li key={i} className="flex items-start gap-2 text-body">
                    <Badge variant={priorityVariant[p.priority] ?? "neutral"}>{p.priority}</Badge>
                    <span className="text-text-secondary">
                      <span className="font-medium text-text">{p.position}</span> age {p.age_range} —{" "}
                      {p.reason}
                    </span>
                  </li>
                ))}
              </ul>
            </ReportSection>
          )}
        </div>
      )}
    </div>
  );
}

function ReportSection({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="px-5 py-3">
      <p className="mb-1 text-caption font-semibold text-text-secondary">
        {title}
      </p>
      {children}
    </div>
  );
}

function BulletList({ items }: { items: string[] }) {
  return (
    <ul className="space-y-1">
      {items.map((item, i) => (
        <li key={i} className="text-body text-text-secondary">
          · {item}
        </li>
      ))}
    </ul>
  );
}
