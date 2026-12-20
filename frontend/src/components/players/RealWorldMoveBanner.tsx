import { Link } from "react-router-dom";

import { useAuth } from "../../hooks/useAuth";
import type { RealWorldMove } from "../../types/api";
import { describeMove } from "../../lib/realWorld";
import { formatDate } from "../../lib/utils";
import FallbackImage from "../ui/FallbackImage";

/**
 * API-Football has the player at another club than the one TransferEx has him
 * registered to (a real-world move TransferEx doesn't have yet). Says so, and
 * changes nothing: a registration changes only through a deal or a staff
 * correction.
 */
export default function RealWorldMoveBanner({ move, isMyPlayer }: { move: RealWorldMove; isMyPlayer: boolean }) {
  const { isSuperuser: isStaff } = useAuth();
  return (
    <div role="note" className="mb-3 flex items-start gap-3 rounded-[14px] bg-warning-bg px-4 py-3 ring-1 ring-warning-ring">
      {move.real_club_logo ? (
        <FallbackImage src={move.real_club_logo} name={move.real_club ?? "?"} kind="club" sizeClass="h-8 w-8 text-caption" colorClass="bg-surface-inset text-text-muted" className="mt-0.5" />
      ) : (
        <span aria-hidden className="mt-0.5 text-section">⇄</span>
      )}
      <div className="min-w-0 text-small">
        {move.case === "arrival" ? (
          // Only TransferEx staff are sent this case (players/real_world.for_viewer).
          <>
            <p className="font-semibold text-text">
              Not registered on TransferEx yet: {describeMove(move)}
            </p>
            <p className="mt-0.5 text-text-secondary">
              Staff only: register or dismiss it in{" "}
              <Link to="/admin/real-world-moves" className="font-semibold text-accent">Admin → Real-world moves</Link>.
              Source: API-Football.
            </p>
          </>
        ) : move.case === "behind_transferx" && move.transferx_move ? (
          // Only TransferEx staff are sent this case (players/real_world.for_viewer).
          <>
            <p className="font-semibold text-text">
              API-Football still has him playing for {move.real_club ?? "his old club"}
              {move.last_played ? ` (last game ${formatDate(move.last_played)})` : ""}, after his TransferEx move to{" "}
              {move.registered_club ?? "his club"} on {formatDate(move.transferx_move.on)}.
            </p>
            <p className="mt-0.5 text-text-secondary">
              Staff only: the clubs aren&rsquo;t told.{" "}
              <Link to="/admin/real-world-moves" className="font-semibold text-accent">Review in Admin → Real-world moves</Link>
            </p>
          </>
        ) : (
          <>
            <p className="font-semibold text-text">Moved in real life: {describeMove(move)}</p>
            <p className="mt-0.5 text-text-secondary">
              On TransferEx he&rsquo;s still registered to {move.registered_club ?? "his old club"}. Source: API-Football.
              {isStaff ? (
                <>{" "}<Link to="/admin/real-world-moves" className="font-semibold text-accent">Apply or confirm it in Admin → Real-world moves</Link></>
              ) : isMyPlayer && " If this is right, TransferEx staff can update his registration."}
            </p>
          </>
        )}
      </div>
    </div>
  );
}
