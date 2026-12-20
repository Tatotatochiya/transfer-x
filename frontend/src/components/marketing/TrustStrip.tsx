import Container from "./Container";
import { TRUST_PILLARS } from "./content";
import IconTile from "./IconTile";

/**
 * Compact 4-column enterprise trust strip right below the hero.
 * Replaces the old generic 5-values grid with concrete institutional guarantees.
 */
export default function TrustStrip() {
  return (
    <section
      id="trust"
      aria-label="Trust and governance"
      className="border-y border-border bg-page py-10 sm:py-12"
    >
      <Container>
        <ul className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4 lg:gap-8">
          {TRUST_PILLARS.map((p) => (
            <li key={p.title} className="flex items-start gap-3.5">
              <IconTile name={p.icon} tone="white" />
              <div className="min-w-0">
                <h2 className="text-body font-bold text-text">{p.title}</h2>
                <p className="mt-1 text-small text-text-secondary">{p.text}</p>
              </div>
            </li>
          ))}
        </ul>
      </Container>
    </section>
  );
}
