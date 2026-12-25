import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";

import type { PlayerDetail } from "../../types/api";
import FallbackImage from "../ui/FallbackImage";
import ClubLink from "../ui/ClubLink";
import VerifiedBadge from "../verification/VerifiedBadge";

const POSITION: Record<string, string> = { GK: "Goalkeeper", DEF: "Defender", MID: "Midfielder", FWD: "Forward" };

// Heights and weights arrive as bare numbers from the vendor ("195"); give them units.
const unit = (v: string | null | undefined, u: string) => (v ? (/^\d+(\.\d+)?$/.test(v.trim()) ? `${v.trim()} ${u}` : v) : null);

/** Commas between whatever is known. */
function list(items: ReactNode[]) {
  return items.filter((x) => x != null && x !== false && x !== "").map((x, i) => <span key={i}>{i > 0 && ", "}{x}</span>);
}

/**
 * Who he is (app-refresh 8.1): the name as the page's only h1, then his
 * position in full, his club and his age, then where he's from and his size.
 * `controls` are Shortlist and More below 1024px, on the back row; `actions`
 * are the buttons from 1024px, beside the name.
 */
export default function PlayerHeader({ player, isMyPlayer, controls, actions }: {
  player: PlayerDetail;
  isMyPlayer: boolean;
  controls: ReactNode;
  actions: ReactNode;
}) {
  const navigate = useNavigate();
  const clubName = player.current_club?.name ?? player.world_team?.name ?? player.team_name ?? null;
  const loan = player.active_loan;
  const parent = loan?.parent_club?.name ?? loan?.parent_world_team?.name;
  const who = list([
    player.position && <b className="font-semibold text-text">{POSITION[player.position] ?? player.position}</b>,
    isMyPlayer ? "your player"
      : clubName ? (
        <ClubLink id={player.current_club?.id ?? player.on_platform_club_id} worldTeamId={player.world_team?.id} name={clubName} />
      ) : player.status === "FREE_AGENT" && "free agent",
    player.age,
  ]);
  const about = list([player.nationality, unit(player.height, "cm"), unit(player.weight, "kg")]);

  return (
    <header>
      <div className="flex items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="-ml-2.5 inline-flex min-h-11 items-center px-2.5 text-body font-medium text-text-secondary hover:text-text"
        >
          ← Back
        </button>
        <div className="-mr-2.5 flex items-center lg:hidden">{controls}</div>
      </div>

      <div className="mt-1 flex items-center gap-4">
        <FallbackImage src={player.photo_url} name={player.name} sizeClass="h-[60px] w-[60px] text-headline" colorClass="bg-surface-inset text-text-secondary" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <h1 className="text-title font-bold tracking-[-0.01em] text-text">{player.name}</h1>
            {player.is_verified_player && <VerifiedBadge />}
          </div>
          {who.length > 0 && <p className="text-body text-text-secondary">{who}</p>}
          {about.length > 0 && <p className="text-body text-text-muted">{about}</p>}
          {/* A loan changes who an approach goes to: the club above holds his
              registration, but the parent club owns him and can sell him. */}
          {loan && (
            <p className="text-small text-text-secondary">
              On loan at {loan.loanee_club?.name ?? loan.loanee_world_team?.name ?? "another club"} until{" "}
              {new Date(loan.end_date).toLocaleDateString("en-GB", { month: "long", year: "numeric" })}
              {parent && `, owned by ${parent}`}
            </p>
          )}
        </div>
        <div className="hidden shrink-0 lg:flex lg:items-center lg:gap-2.5">{actions}</div>
      </div>
    </header>
  );
}
