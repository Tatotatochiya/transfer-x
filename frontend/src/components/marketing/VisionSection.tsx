import { VISION } from "./content";
import IconTile from "./IconTile";
import { Icon } from "./icons";
import Section from "./Section";

/**
 * Principles and long-term vision band: 5 core pillars (with Transparency
 * scoped strictly to the clubs and agents inside a deal) plus the Our Vision
 * callout, styled natively in TransferEx's light/dark semantic tokens.
 */
export default function VisionSection() {
  return (
    <div className="border-b border-border">
      <Section id="vision" band="surface" kicker={VISION.kicker} title={VISION.title}>
        <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5 lg:gap-4">
          {VISION.pillars.map((p) => (
            <li
              key={p.title}
              className="flex flex-col rounded-[20px] bg-page p-5 ring-1 ring-border"
            >
              <IconTile name={p.icon} tone="white" />
              <h3 className="mt-4 text-section font-bold text-text">{p.title}</h3>
              <p className="mt-1.5 text-small text-text-secondary">{p.text}</p>
            </li>
          ))}
        </ul>

        <div className="mt-6 flex flex-col gap-4 rounded-[20px] bg-accent-bg px-6 py-5 ring-1 ring-accent-ring sm:flex-row sm:items-center sm:gap-6 sm:px-8 sm:py-6">
          <div className="flex items-center gap-3.5 sm:shrink-0">
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-surface text-accent ring-1 ring-accent-ring">
              <Icon name="globe" size={22} />
            </span>
            <p className="text-headline font-bold text-accent">{VISION.visionLabel}</p>
          </div>
          <span aria-hidden="true" className="hidden h-10 w-px shrink-0 bg-accent-ring sm:block" />
          <p className="text-body text-text">{VISION.visionStatement}</p>
        </div>
      </Section>
    </div>
  );
}
