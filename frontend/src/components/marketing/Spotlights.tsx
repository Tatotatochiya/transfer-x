import Container from "./Container";
import { ASK, DEAL_ROOM } from "./content";
import AskPreview from "./previews/AskPreview";
import DealRoomPreview from "./previews/DealRoomPreview";
import Spotlight from "./Spotlight";

/** The deal room and Ask TransferEx, one after the other on a white band (marketing-page §6.7). */
export default function Spotlights() {
  return (
    <section aria-label="In the product" className="bg-surface py-16 sm:py-20 lg:py-24">
      <Container className="space-y-16 sm:space-y-[72px] lg:space-y-[88px]">
        <Spotlight id="deal-room-title" {...DEAL_ROOM} artFirst art={<DealRoomPreview className="mx-auto" />} />
        <Spotlight id="ask-title" {...ASK} kickerClassName="text-ai-text" tone="ai" art={<AskPreview className="mx-auto" />} />
      </Container>
    </section>
  );
}
