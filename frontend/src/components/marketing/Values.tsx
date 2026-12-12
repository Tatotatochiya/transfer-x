import { VALUES } from "./content";
import { Icon } from "./icons";

/** The banner's values (marketing-page §6.3), inside the hero band. Five or four (Q2): the grid adapts. */
export default function Values() {
  const five = VALUES.length === 5;
  return (
    <div id="values" aria-labelledby="values-title" role="region">
      <h2 id="values-title" className="sr-only">Our values</h2>
      <ul className={`grid gap-3 sm:gap-4 ${five ? "grid-cols-2 sm:grid-cols-3 lg:grid-cols-5" : "grid-cols-2 lg:grid-cols-4"}`}>
        {VALUES.map((v, i) => (
          <li key={v.title} className={`rounded-2xl bg-page p-4 sm:p-5 ${five && i === 4 ? "col-span-2 sm:col-span-1" : ""}`}>
            <span className="grid h-12 w-12 place-items-center rounded-xl bg-surface text-text ring-1 ring-border">
              <Icon name={v.icon} size={26} stroke={1.9} />
            </span>
            <h3 className="mt-4 text-section font-bold text-text">{v.title}</h3>
            <p className="mt-1.5 text-small text-text-secondary">{v.text}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
