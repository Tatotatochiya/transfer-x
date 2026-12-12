import StageSteps from "../board/StageSteps";
import { HOW } from "./content";
import Section from "./Section";

/** Five steps, each with the Transfers board's own stage bars (marketing-page §6.6). */
export default function HowItWorks() {
  return (
    <Section id="how" band="page" kicker={HOW.kicker} title={HOW.title}>
      <ol className="grid gap-3 sm:grid-cols-3 sm:gap-4 lg:grid-cols-5">
        {HOW.steps.map((s, i) => (
          <li key={s.title} className="rounded-2xl bg-surface p-5 ring-1 ring-border">
            <StageSteps column={s.column} label={s.title} />
            <p className="mt-4 text-caption font-semibold text-text-muted">Step {i + 1}</p>
            <h3 className="mt-1 text-section font-bold text-text">{s.title}</h3>
            <p className="mt-1.5 text-body text-text-secondary">{s.text}</p>
          </li>
        ))}
      </ol>
    </Section>
  );
}
