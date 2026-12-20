import { PLATFORM } from "./content";
import IconTile from "./IconTile";
import Section from "./Section";
import Ticks from "./Ticks";

/**
 * High-level 3-pillar platform overview.
 * Replaces the repeated Exchange, 12-card Features, HowItWorks, and Spotlight sections
 * so the public page focuses on institutional outcomes without exposing internal choreography.
 */
export default function PlatformOverview() {
  return (
    <Section id="platform" kicker={PLATFORM.kicker} title={PLATFORM.title} lead={PLATFORM.lead}>
      <div className="grid gap-4 lg:grid-cols-3 lg:gap-5">
        {PLATFORM.pillars.map((pillar) => (
          <article
            key={pillar.title}
            className="flex flex-col rounded-2xl bg-surface p-6 ring-1 ring-border sm:p-7"
          >
            <IconTile name={pillar.icon} tone="inset" />
            <h3 className="mt-5 text-headline font-bold text-text">{pillar.title}</h3>
            <p className="mt-2 text-body text-text-secondary">{pillar.text}</p>
            <div className="mt-6 flex-1 border-t border-rule-faint pt-5">
              <Ticks items={pillar.ticks} />
            </div>
          </article>
        ))}
      </div>
    </Section>
  );
}
