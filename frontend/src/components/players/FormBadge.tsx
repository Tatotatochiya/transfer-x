import { formText } from "../../lib/form";

/** "Form 83", or "None yet" with no score or no games behind it. Plain text. */
export default function FormBadge({ score, games }: {
  score: number | null | undefined;
  /** Games behind the score, when known: 0 from no games isn't a score. */
  games?: number;
}) {
  const n = Number(score); // the API may send a Decimal as a string
  if (score == null || (n === 0 && games === 0)) return <span className="text-small text-text-muted">None yet</span>;
  return (
    <span className={`whitespace-nowrap text-caption font-semibold tabular-nums ${formText(n)}`} title={`Form score: ${n.toFixed(1)}`}>
      Form {Math.round(n)}
    </span>
  );
}
