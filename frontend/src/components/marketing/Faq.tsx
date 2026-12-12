import { FAQ } from "./content";
import Section, { SectionHeading } from "./Section";

/** Four questions as <details> (marketing-page §6.10), in a 900px column; the first is open. */
export default function Faq() {
  return (
    <Section id="faq">
      <div className="mx-auto max-w-[900px]">
        <SectionHeading id="faq-title" kicker={FAQ.kicker} title={FAQ.title} className="mb-8 lg:mb-10" />
        <div className="border-t border-border">
          {FAQ.items.map((item, i) => (
            <details key={item.q} open={i === 0} className="group border-b border-border">
              <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-4 py-5 text-section font-semibold text-text sm:text-headline [&::-webkit-details-marker]:hidden">
                {item.q}
                <span aria-hidden="true" className="relative grid h-7 w-7 shrink-0 place-items-center rounded-full bg-surface-inset">
                  <span className="absolute h-0.5 w-3 rounded-full bg-text" />
                  <span className="absolute h-3 w-0.5 rounded-full bg-text group-open:hidden" />
                </span>
              </summary>
              <p className="pb-5 pr-11 text-body text-text-secondary">{item.a}</p>
            </details>
          ))}
        </div>
      </div>
    </Section>
  );
}
