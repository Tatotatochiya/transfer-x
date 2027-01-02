import { useState } from "react";
import { Link } from "react-router-dom";
import TransferExLogo from "../../components/brand/TransferExLogo";
import Icon from "../../components/layout/Icon";
import type { IconName } from "../../components/layout/Icon";

type ActorType = "CLUB" | "AGENT" | "PLAYER";

const LABEL_CLS = "mb-1.5 block text-body font-medium text-text-secondary";

interface TypeCardProps {
  icon: IconName;
  title: string;
  description: string;
  selected: boolean;
  onSelect: () => void;
}

function TypeCard({ icon, title, description, selected, onSelect }: TypeCardProps) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onSelect}
      className={`flex flex-col items-start gap-1 rounded-xl p-4 text-left ring-1 transition-all ${
        selected
          ? "bg-accent-bg ring-accent text-text"
          : "bg-surface ring-input-border text-text-muted hover:ring-accent hover:text-text"
      }`}
    >
      <Icon name={icon} className={`h-5 w-5 mb-1 ${selected ? "text-accent" : ""}`} />
      <span className="text-body font-semibold text-text">{title}</span>
      <span className="text-caption leading-snug">{description}</span>
    </button>
  );
}

export default function RegisterPage() {
  const [actorType, setActorType] = useState<ActorType>("CLUB");

  return (
    <div className="flex min-h-screen items-center justify-center bg-page px-4 py-12">
      <div className="w-full max-w-lg">
        <div className="mb-8 text-center">
          <Link to="/welcome" aria-label="TransferEx home" className="inline-flex justify-center rounded-md focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent">
            <TransferExLogo size={28} />
          </Link>
          <h1 className="mt-5 text-title-sm sm:text-title font-semibold text-text">Join TransferEx</h1>
          <p className="mt-1 text-small text-text-muted">Every account on TransferEx is invited and verified.</p>
        </div>

        <div className="rounded-xl bg-surface p-8 ring-1 ring-border space-y-5">
          <div>
            <p className={LABEL_CLS}>I am a…</p>
            <div className="grid grid-cols-3 gap-2">
              <TypeCard
                icon="shield"
                title="Club"
                description="Buy, sell, and manage players"
                selected={actorType === "CLUB"}
                onSelect={() => setActorType("CLUB")}
              />
              <TypeCard
                icon="briefcase"
                title="Agent"
                description="Represent players in deals"
                selected={actorType === "AGENT"}
                onSelect={() => setActorType("AGENT")}
              />
              <TypeCard
                icon="user"
                title="Player"
                description="Manage your career"
                selected={actorType === "PLAYER"}
                onSelect={() => setActorType("PLAYER")}
              />
            </div>
          </div>

          {actorType === "CLUB" && (
            <div className="rounded-lg bg-surface-inset px-4 py-4 ring-1 ring-border">
              <p className="text-body font-semibold text-text">Clubs join TransferEx by invitation</p>
              <p className="mt-1 text-small text-text-muted">
                Every club on TransferEx is invited and verified by our team, so the club you deal with is
                the club it says it is. If you already have an invitation, use the link in your email.
              </p>
              <Link to="/welcome#demo" className="mt-3 inline-block text-small font-semibold text-accent hover:underline">
                Request an invitation →
              </Link>
            </div>
          )}

          {actorType === "AGENT" && (
            <div className="rounded-lg bg-surface-inset px-4 py-4 ring-1 ring-border">
              <p className="text-body font-semibold text-text">Agents join TransferEx by invitation</p>
              <p className="mt-1 text-small text-text-muted">
                Registered agents are vetted by our team before representing players or negotiating terms in deals.
                Contact TransferEx with your agency and licence details to be invited.
              </p>
              <Link to="/welcome#demo" className="mt-3 inline-block text-small font-semibold text-accent hover:underline">
                Get in touch →
              </Link>
            </div>
          )}

          {actorType === "PLAYER" && (
            <div className="rounded-lg bg-surface-inset px-4 py-4 ring-1 ring-border">
              <p className="text-body font-semibold text-text">Players join by invitation from their club</p>
              <p className="mt-1 text-small text-text-muted">
                Your account lets you review and accept the personal terms clubs offer you, so it is set up
                by the club you play for. Ask your club to invite you, then use the link in your invitation
                email. Your agent can also accept terms on your behalf.
              </p>
            </div>
          )}
        </div>

        <p className="mt-6 text-center text-small text-text-muted">
          Already have an account?{" "}
          <Link to="/login" className="text-accent hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
