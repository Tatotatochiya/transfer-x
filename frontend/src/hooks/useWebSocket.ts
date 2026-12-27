/**
 * Connects to the backend WebSocket endpoint and invalidates TanStack Query
 * cache keys when the server pushes an event.
 *
 * Auth: access token is sent as the first JSON frame after open
 * (`{"type":"auth","token":...}`), never in the URL query string so tokens
 * never land in proxy or access logs.
 *
 * Reconnect: exponential backoff capped at 30s. 4001 means the access token
 * expired: refresh it and the new token reconnects (at most once a minute, so
 * a token the server keeps refusing can't loop). 4003 means signed out or
 * deactivated: stay closed (TX-16).
 */

import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useAuthStore } from "../store/auth";
import { refreshAccessToken } from "../lib/api";

const BASE_URL = import.meta.env.VITE_WS_URL ?? "";  // falls back to same host
const MAX_BACKOFF_MS = 30_000;
const CLOSE_TOKEN_EXPIRED = 4001;
const CLOSE_SIGNED_OUT = 4003;
const REFRESH_EVERY_MS = 60_000;
let lastRefreshAt = 0;

/** Test hook: forget the last refresh. */
export function _resetWsRefresh(): void {
  lastRefreshAt = 0;
}

function wsUrl(): string {
  if (BASE_URL) {
    return `${BASE_URL}/ws`;
  }
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  if (import.meta.env.DEV) {
    // Vite dev server proxies /api/* (incl. websockets) to the backend.
    return `${proto}://${window.location.host}/api/ws`;
  }
  // Built bundle (Docker's `serve -s dist`) has no proxy — hit the backend
  // directly on whatever host served this page, same as lib/api.ts.
  return `${proto}://${window.location.hostname}:8001/ws`;
}

type WsEvent =
  | { type: "SALE_UPDATED"; id: string }
  | { type: "BID_PLACED"; sale_id: string }
  | { type: "OFFER_UPDATED"; id: string }
  | { type: "DEAL_UPDATED"; id: string }
  | { type: "NOTIFICATION" };

export function useWebSocket(): void {
  const queryClient = useQueryClient();
  const { accessToken } = useAuthStore();
  const socketRef = useRef<WebSocket | null>(null);
  const backoffRef = useRef<number>(1_000);
  const timeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const unmountedRef = useRef(false);

  useEffect(() => {
    if (!accessToken) return;

    unmountedRef.current = false;

    function connect() {
      if (unmountedRef.current) return;

      const ws = new WebSocket(wsUrl());
      socketRef.current = ws;

      ws.onopen = () => {
        backoffRef.current = 1_000; // reset backoff on successful connect
        ws.send(JSON.stringify({ type: "auth", token: accessToken! }));
      };

      ws.onmessage = (event) => {
        let msg: WsEvent;
        try {
          msg = JSON.parse(event.data) as WsEvent;
        } catch {
          return;
        }

        switch (msg.type) {
          case "BID_PLACED":
            queryClient.invalidateQueries({ queryKey: ["sales", msg.sale_id] });
            queryClient.invalidateQueries({ queryKey: ["sales", msg.sale_id, "bids"] });
            queryClient.invalidateQueries({ queryKey: ["sales", msg.sale_id, "order-book"] });
            queryClient.invalidateQueries({ queryKey: ["offers", "competition"] });
            queryClient.invalidateQueries({ queryKey: ["dashboard"] });
            break;

          case "SALE_UPDATED":
            queryClient.invalidateQueries({ queryKey: ["sales"] }); // prefix — covers lists, detail, bids, order-book
            queryClient.invalidateQueries({ queryKey: ["offers", "competition"] });
            queryClient.invalidateQueries({ queryKey: ["dashboard"] });
            break;

          case "OFFER_UPDATED":
            queryClient.invalidateQueries({ queryKey: ["offers", msg.id] });
            queryClient.invalidateQueries({ queryKey: ["conversation"] });
            queryClient.invalidateQueries({ queryKey: ["offers", "received"] });
            queryClient.invalidateQueries({ queryKey: ["offers", "sent"] });
            queryClient.invalidateQueries({ queryKey: ["offers", "competition"] });
            queryClient.invalidateQueries({ queryKey: ["dashboard"] });
            // Who holds the move changed: the reminder line follows it (MoveReminder).
            queryClient.invalidateQueries({ queryKey: ["reminders", "offer", msg.id] });
            break;

          case "DEAL_UPDATED":
            queryClient.invalidateQueries({ queryKey: ["reminders", "deal", msg.id] });
            queryClient.invalidateQueries({ queryKey: ["deals", msg.id] });
            queryClient.invalidateQueries({ queryKey: ["conversation"] });
            queryClient.invalidateQueries({ queryKey: ["deals"] });
            queryClient.invalidateQueries({ queryKey: ["dashboard"] });
            break;

          case "NOTIFICATION":
            queryClient.invalidateQueries({ queryKey: ["notifications", "unread-count"] });
            queryClient.invalidateQueries({ queryKey: ["notifications"] });
            // A new message is announced as an alert: show it wherever it's being read.
            queryClient.invalidateQueries({ queryKey: ["conversation"] });
            queryClient.invalidateQueries({ queryKey: ["conversations"] });
            break;
        }
      };

      ws.onclose = (event) => {
        socketRef.current = null;
        if (unmountedRef.current || event.code === CLOSE_SIGNED_OUT) return;
        if (event.code === CLOSE_TOKEN_EXPIRED) {
          // A new token changes accessToken, which reruns this effect and reconnects.
          const now = Date.now();
          if (now - lastRefreshAt < REFRESH_EVERY_MS) return;
          lastRefreshAt = now;
          refreshAccessToken().catch(() => {});
          return;
        }

        timeoutRef.current = setTimeout(() => {
          backoffRef.current = Math.min(backoffRef.current * 2, MAX_BACKOFF_MS);
          connect();
        }, backoffRef.current);
      };

      ws.onerror = () => {
        ws.close();
      };
    }

    connect();

    return () => {
      unmountedRef.current = true;
      if (timeoutRef.current) clearTimeout(timeoutRef.current);
      socketRef.current?.close();
    };
  }, [accessToken, queryClient]);
}
