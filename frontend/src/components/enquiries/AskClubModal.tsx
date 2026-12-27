import { useId, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import api from "../../lib/api";
import { getApiError } from "../../lib/utils";
import type { Enquiry } from "../../types/api";
import Button from "../ui/Button";
import ClubSearch from "../ui/ClubSearch";
import Modal from "../ui/Modal";
import { openConversationPath } from "./enquiryConflict";

type ClubRef = { id: string; name: string };

/**
 * The selling club writes first: "would you be interested in him?" An enquiry
 * from then on, so the other club can answer, or make an offer from it.
 */
export default function AskClubModal({ onClose, player, club: suggested, ownClubId }: {
  onClose: () => void;
  player: { id: string; name: string };
  /** Chosen already, from "Who might want him?"; otherwise they search. */
  club?: ClubRef;
  ownClubId?: string;
}) {
  const id = useId();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [club, setClub] = useState<ClubRef | null>(suggested ?? null);
  const [body, setBody] = useState(`Would you be interested in ${player.name}?`);
  const [error, setError] = useState<string | null>(null);

  const send = useMutation({
    mutationFn: () => api.post<Enquiry>("/enquiries/approach", { player_id: player.id, club_id: club!.id, body }).then((r) => r.data),
    onSuccess: (enquiry) => {
      queryClient.invalidateQueries({ queryKey: ["enquiries"] });
      queryClient.invalidateQueries({ queryKey: ["board"] });
      onClose();
      navigate(`/enquiries/${enquiry.id}`);
    },
    onError: (err: unknown) => {
      const open = openConversationPath(err);
      if (open) { onClose(); navigate(open); return; }
      setError(getApiError(err, "Could not send the message."));
    },
  });

  return (
    <Modal open onClose={onClose} title={club ? `Ask ${club.name} about ${player.name}` : `Ask a club about ${player.name}`}>
      <form className="space-y-4 px-6 py-5" onSubmit={(e) => { e.preventDefault(); setError(null); if (club) send.mutate(); }}>
        <p className="text-small text-text-muted">
          {club ? `${club.name} will see that your club is asking.` : "They will see that your club is asking."} It commits neither of you to anything.
          Other clubs aren't told.
        </p>
        {!suggested && (
          <div>
            <label htmlFor={id} className="mb-1.5 block text-body font-semibold text-text-secondary">Club</label>
            {club ? (
              <p className="flex items-center justify-between gap-3 text-body text-text">
                {club.name}
                <button type="button" onClick={() => { setClub(null); setError(null); }}
                  className="inline-flex min-h-11 items-center font-semibold text-accent lg:min-h-0">Change</button>
              </p>
            ) : <ClubSearch id={id} exclude={[ownClubId]} onPick={setClub} />}
          </div>
        )}
        <textarea
          value={body}
          onChange={(e) => setBody(e.target.value)}
          rows={4}
          maxLength={2000}
          required
          aria-label="Message"
          className="w-full resize-none rounded-lg bg-surface px-3 py-2.5 text-input text-text ring-1 ring-input-border focus:outline-none focus:ring-accent lg:text-body"
        />
        {error && <p role="alert" className="text-body text-danger-text">{error}</p>}
        <div className="flex gap-3">
          <Button type="submit" variant="primary" size="md" loading={send.isPending} disabled={!club || !body.trim()}>Send message</Button>
          <Button type="button" variant="ghost" size="md" onClick={onClose}>Cancel</Button>
        </div>
      </form>
    </Modal>
  );
}
