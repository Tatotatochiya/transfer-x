import { EXCHANGE } from "./content";
import IconTile from "./IconTile";
import OrderBookPreview from "./previews/OrderBookPreview";
import Container from "./Container";
import { SectionHeading } from "./Section";

/** Built like an exchange (marketing-page §6.4): three points beside the order book. */
export default function Exchange() {
  return (
    <section id="exchange" aria-labelledby="exchange-title" className="border-y border-border bg-page py-16 sm:py-20 lg:py-24">
      <Container className="grid items-center gap-10 lg:grid-cols-2 lg:gap-16">
        <div>
          <SectionHeading id="exchange-title" kicker={EXCHANGE.kicker} title={EXCHANGE.title} lead={EXCHANGE.lead} />
          <ul className="mt-8 space-y-6">
            {EXCHANGE.points.map((p) => (
              <li key={p.title} className="flex gap-4">
                <IconTile name={p.icon} />
                <span>
                  <span className="block text-section font-bold text-text">{p.title}</span>
                  <span className="mt-1 block text-body text-text-secondary">{p.text}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
        <div className="mx-auto w-full max-w-[560px] rounded-3xl bg-surface p-4 ring-1 ring-border sm:p-10 lg:max-w-none">
          <OrderBookPreview className="mx-auto" />
        </div>
      </Container>
    </section>
  );
}
