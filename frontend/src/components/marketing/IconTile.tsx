import { Icon, type IconName } from "./icons";

/** A 44px icon tile: white with a ring on grey bands, grey on white ones. */
export default function IconTile({ name, tone = "white" }: { name: IconName; tone?: "white" | "inset" }) {
  const cls = tone === "inset" ? "bg-surface-inset text-text" : "bg-surface text-text ring-1 ring-border";
  return (
    <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-xl ${cls}`}>
      <Icon name={name} size={22} />
    </span>
  );
}
