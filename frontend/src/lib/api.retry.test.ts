import { afterEach, describe, expect, it } from "vitest";
import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from "axios";

import api from "./api";
import { useAuthStore } from "../store/auth";

/** Answers 401 to any request carrying a token; `publicOk` decides the rest. */
function server(publicOk: boolean) {
  const seen: (string | undefined)[] = [];
  api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    const auth = config.headers?.Authorization as string | undefined;
    seen.push(auth);
    const response = { data: { ok: true }, status: 200, statusText: "OK", headers: {}, config } as AxiosResponse;
    if (auth || !publicOk) {
      throw new AxiosError("401", "ERR_BAD_REQUEST", config, null, { ...response, status: 401, data: {} });
    }
    return response;
  };
  return seen;
}

describe("an expired token with no way to refresh it", () => {
  afterEach(() => {
    localStorage.clear();
    useAuthStore.setState({ accessToken: null, refreshToken: null, viewAs: false });
  });

  it("signs out, and a public page still loads, signed out", async () => {
    useAuthStore.setState({ accessToken: "expired", refreshToken: null });
    const seen = server(true);
    const res = await api.get("/players/market");
    expect(res.data).toEqual({ ok: true });
    expect(seen).toEqual(["Bearer expired", undefined]);
    expect(useAuthStore.getState().accessToken).toBeNull();
  });

  it("a signed-in endpoint still fails", async () => {
    useAuthStore.setState({ accessToken: "expired", refreshToken: null });
    server(false);
    await expect(api.get("/clubs/me")).rejects.toMatchObject({ response: { status: 401 } });
  });
});
