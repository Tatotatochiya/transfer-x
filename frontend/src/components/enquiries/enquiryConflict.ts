/** Where the conversation already is, when the API says one is open (409): its page, or null. */
export function openConversationPath(err: unknown): string | null {
  const r = (err as { response?: { status?: number; data?: { detail?: { enquiry_id?: string; offer_id?: string } } } })?.response;
  if (r?.status !== 409) return null;
  const { enquiry_id, offer_id } = r.data?.detail ?? {};
  return enquiry_id ? `/enquiries/${enquiry_id}` : offer_id ? `/offers/${offer_id}` : null;
}
