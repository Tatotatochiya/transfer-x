import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { Enquiry } from "../../types/api";
import Button from "../../components/ui/Button";
import Spinner from "../../components/ui/Spinner";
import { useConfirm } from "../../context/ConfirmContext";
import { useToast } from "../../context/ToastContext";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { getApiError } from "../../lib/utils";
import ConversationPanel from "../../components/conversation/ConversationPanel";
import ClubLink from "../../components/ui/ClubLink";
import PlayerLink from "../../components/ui/PlayerLink";
import MoveReminder from "../../components/transfer/MoveReminder";

/**
 * One enquiry's thread. The asking club can move to a formal offer from here
 * when it is ready — the enquiry itself reserves and commits nothing.
 */
export default function EnquiryDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const confirm = useConfirm();
  const { addToast } = useToast();
  const { can } = useClubCapabilities();

  const { data: e, isLoading, isError } = useQuery<Enquiry>({
    queryKey: ["enquiries", id],
    queryFn: () => api.get<Enquiry>(`/enquiries/${id}`).then((r) => r.data),
    enabled: !!id,
  });

  const refresh = (updated: Enquiry) => {
    queryClient.setQueryData(["enquiries", id], updated);
    queryClient.invalidateQueries({ queryKey: ["enquiries"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  };
  const close = useMutation({
    mutationFn: () => api.post<Enquiry>(`/enquiries/${id}/close`).then((r) => r.data),
    onSuccess: refresh,
    onError: (err: unknown) => addToast(getApiError(err, "Could not close."), "error"),
  });

  if (isLoading) return <div className="flex justify-center py-20"><Spinner size="lg" /></div>;
  if (isError || !e) return <p className="text-body text-danger-text">Enquiry not found.</p>;

  const other = e.role === "owning" ? e.asking_club : e.owning_club;
  const open = e.status === "OPEN";
  const canWrite = can("MARKET_WRITE");

  return (
    <div className="max-w-2xl">
      <button onClick={() => navigate("/board")} className="mb-6 text-body text-text-muted hover:text-text">
        ← Transfers
      </button>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-title-sm sm:text-title font-bold text-text"><PlayerLink id={e.player_id} name={e.player_name ?? "Player"} photoUrl={e.player_photo_url ?? null} size="lg" /></h1>
          <p className="mt-1 flex flex-wrap items-center gap-1.5 text-small text-text-muted">
            {e.started_by_owner ? (
              e.role === "owning"
                ? <>You asked <ClubLink id={other.id} name={other.name} crestUrl={other.crest_url ?? null} /> if they want your player</>
                : <><ClubLink id={other.id} name={other.name} crestUrl={other.crest_url ?? null} /> asked if you want their player</>
            ) : e.role === "owning" ? (
              <><ClubLink id={other.id} name={other.name} crestUrl={other.id ? other.crest_url ?? null : undefined} /> is asking about your player</>
            ) : (
              <>You asked <ClubLink id={other.id} name={other.name} crestUrl={other.id ? other.crest_url ?? null : undefined} /></>
            )}
            {e.is_anonymous && (e.role === "owning" ? " — anonymously" : " — anonymously; they see only your league")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {e.role === "asking" && open && canWrite && (
            <Button
              variant="primary"
              size="sm"
              onClick={() => {
                const qs = new URLSearchParams({ player_id: e.player_id });
                if (e.open_sale_id) qs.set("sale_id", e.open_sale_id);
                if (e.is_anonymous) qs.set("is_anonymous", "true");
                navigate(`/offers/new?${qs.toString()}`);
              }}
            >
              Make an offer
            </Button>
          )}
          {open && canWrite && (
            <Button
              variant="ghost"
              size="sm"
              loading={close.isPending}
              onClick={async () => {
                if (await confirm({ title: "Close this enquiry", message: e.started_by_owner && e.role === "asking"
                  ? `${other.name} will be told, and can't ask you about him again for a month.` : "Neither club can write in it afterwards.", confirmLabel: "Close" })) {
                  close.mutate();
                }
              }}
            >
              Close
            </Button>
          )}
        </div>
      </div>

      {open && <MoveReminder subjectType="enquiry" subjectId={e.id} className="mb-4 rounded-xl bg-surface px-5 py-3 ring-1 ring-border" />}

      {/* The whole transfer's conversation (product ADR 0008): this enquiry,
          then any offer and deal that follow it. */}
      <div className="rounded-xl bg-surface p-5 ring-1 ring-border">
        <ConversationPanel context={{ enquiryId: e.id }} placeholder="Write a reply…" />
        {!open && (
          <p className="mt-3 border-t border-rule-faint pt-3 text-small text-text-muted">
            {e.offer_id ? (
              <>This enquiry became an offer. <Link to={`/offers/${e.offer_id}`} className="font-semibold text-accent">Open the offer →</Link></>
            ) : "This enquiry is closed."}
          </p>
        )}
      </div>
    </div>
  );
}
