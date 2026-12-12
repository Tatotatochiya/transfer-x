import { FEATURES, PLATFORM } from "./content";
import IconTile from "./IconTile";
import Section from "./Section";

/** The platform's twelve features (marketing-page §6.5). Cards, not links. */
export default function Features() {
  return (
    <Section id="platform" kicker={PLATFORM.kicker} title={PLATFORM.title} lead={PLATFORM.lead}>
      <ul className="grid gap-3 sm:grid-cols-2 sm:gap-4 lg:grid-cols-4">
        {FEATURES.map((f) => (
          <li key={f.title}
            className="grid grid-cols-[44px_1fr] gap-x-3.5 rounded-2xl bg-surface p-[18px] ring-1 ring-border sm:block sm:p-[22px]">
            <IconTile name={f.icon} tone={f.ai ? "ai" : "inset"} />
            <span className="sm:mt-4 sm:block">
              <span className="block text-section font-bold text-text">{f.title}</span>
              <span className="mt-1.5 block text-body text-text-secondary">{f.text}</span>
            </span>
          </li>
        ))}
      </ul>
    </Section>
  );
}
