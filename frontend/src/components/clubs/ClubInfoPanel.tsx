import type { ClubPublic } from "../../types/api";

/** Clean enterprise club metadata panel (no emojis or vestigial club role). */
export default function ClubInfoPanel({
  club,
  squadSize,
  openListings,
}: {
  club: ClubPublic;
  squadSize: number | null;
  openListings: number | null;
}) {
  const memberSince = new Date(club.created_at).getFullYear();

  const items = [
    club.league_name && { label: "League", value: club.league_name },
    club.city && { label: "City", value: club.city },
    club.country && { label: "Country", value: club.country },
    squadSize != null && squadSize > 0 && { label: "Squad", value: `${squadSize} players` },
    openListings != null && openListings > 0 && { label: "Open listings", value: String(openListings) },
    { label: "Member since", value: String(memberSince) },
  ].filter(Boolean) as { label: string; value: string }[];

  return (
    <div className="rounded-xl bg-surface ring-1 ring-border px-5 py-4">
      <p className="mb-3 text-caption font-semibold text-text-secondary">Club info</p>
      <dl className="divide-y divide-rule-faint">
        {items.map((item) => (
          <div key={item.label} className="flex items-center justify-between gap-4 py-2 first:pt-0 last:pb-0">
            <dt className="text-small text-text-muted">{item.label}</dt>
            <dd className="text-body font-medium text-text text-right tabular-nums">{item.value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
