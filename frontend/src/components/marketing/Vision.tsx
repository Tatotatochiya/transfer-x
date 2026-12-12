import Container from "./Container";
import { VALUES, VISION } from "./content";
import { Icon } from "./icons";

/** The banner's vision, then the values as one line (marketing-page §6.9). Sentence case, never capitals. */
export default function Vision() {
  return (
    <section aria-labelledby="vision-title" className="bg-surface pt-16 sm:pt-20 lg:pt-24">
      <Container>
        <div className="flex flex-col items-start gap-5 rounded-3xl bg-page p-6 ring-1 ring-border sm:flex-row sm:items-center sm:gap-6 sm:px-10 sm:py-8">
          <span className="grid h-[72px] w-[72px] shrink-0 place-items-center rounded-full bg-surface ring-1 ring-border">
            <Icon name="globe" size={40} stroke={1.7} className="text-brand-mark" />
          </span>
          <span aria-hidden="true" className="hidden h-14 w-px bg-border lg:block" />
          <div className="flex flex-col gap-2 lg:flex-row lg:items-center lg:gap-8">
            <h2 id="vision-title" className="shrink-0 text-display-sm font-bold text-text">{VISION.title}</h2>
            <span aria-hidden="true" className="hidden h-14 w-px shrink-0 bg-border lg:block" />
            <p className="text-headline font-normal text-text-secondary">{VISION.text}</p>
          </div>
        </div>
        <p className="mt-6 flex flex-wrap justify-center gap-x-4 leading-8 text-body font-semibold text-text-secondary sm:gap-x-0">
          {VALUES.map((v, i) => (
            <span key={v.title} className="flex items-center">
              {i > 0 && <span aria-hidden="true" className="hidden px-4 text-border sm:inline">|</span>}
              {v.title}
            </span>
          ))}
        </p>
      </Container>
    </section>
  );
}
