import type { ReactNode } from "react";

import { SectionHeading } from "./Section";
import Ticks from "./Ticks";

/**
 * A spotlight (marketing-page §6.7): text and ticks beside art in a well. The
 * art sits left or right on laptops; below 1024px the text always comes first.
 */
export default function Spotlight({ id, kicker, kickerClassName, title, lead, ticks, tone = "success", art, artFirst = false }: {
  id: string;
  kicker: string;
  kickerClassName?: string;
  title: string;
  lead: string;
  ticks: string[];
  tone?: "success" | "ai";
  art: ReactNode;
  artFirst?: boolean;
}) {
  return (
    <div className="grid items-center gap-10 lg:grid-cols-2 lg:gap-16">
      <div className={artFirst ? "lg:order-2" : ""}>
        <SectionHeading id={id} kicker={kicker} kickerClassName={kickerClassName} title={title} lead={lead} />
        <div className="mt-7"><Ticks items={ticks} tone={tone} /></div>
      </div>
      <div className={`mx-auto w-full max-w-[560px] rounded-3xl bg-page p-4 ring-1 ring-border sm:p-10 lg:max-w-none ${artFirst ? "lg:order-1" : ""}`}>
        {art}
      </div>
    </div>
  );
}
