import api from "./api";

/** The marketing page's form (backend app/marketing, POST /public/contact-requests). */
export interface ContactRequestBody {
  kind: "DEMO" | "CONTACT";
  name: string;
  email: string;
  organisation: string;
  role: string | null;
  message: string | null;
  /** The honeypot: always empty from a person. */
  website: string;
}

export function submitContactRequest(body: ContactRequestBody): Promise<void> {
  return api.post("/public/contact-requests", body).then(() => undefined);
}
