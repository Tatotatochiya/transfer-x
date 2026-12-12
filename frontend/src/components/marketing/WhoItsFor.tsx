import { buttonClasses } from "../ui/Button";
import { WHO } from "./content";
import IconTile from "./IconTile";
import Section, { openDemo } from "./Section";
import Ticks from "./Ticks";

/** Clubs, and agents and intermediaries (marketing-page §6.8). The cards' buttons line up at the bottom. */
export default function WhoItsFor() {
  return (
    <Section id="who" band="page" kicker={WHO.kicker} title={WHO.title}>
      <div className="grid gap-4 md:grid-cols-2 lg:gap-5">
        {WHO.cards.map((c) => (
          <article key={c.title} className="flex flex-col rounded-[20px] bg-surface p-6 ring-1 ring-border sm:p-[30px]">
            <IconTile name={c.icon} tone="inset" />
            <h3 className="mt-5 text-headline font-bold text-text">{c.title}</h3>
            <p className="mt-1.5 text-body text-text-secondary">{c.text}</p>
            <div className="mt-6 flex-1"><Ticks items={c.ticks} /></div>
            <a href="#demo" onClick={() => openDemo(c.button.mode)}
              className={`${buttonClasses(c.button.variant, "md")} mt-7 w-full sm:w-fit`}>
              {c.button.label}
            </a>
          </article>
        ))}
      </div>
    </Section>
  );
}
