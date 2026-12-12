import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import App from "./App.tsx";
// Inter for everyone, self-hosted (marketing-page Q4): the CSS named it but
// nothing loaded it, so machines without Inter got the system font.
import "@fontsource-variable/inter";
import "./index.css";
import { registerServiceWorker } from "./lib/push";
import { installErrorReporting } from "./lib/errorReporting";

// Shows phone and desktop notifications (public/sw.js). It caches nothing.
registerServiceWorker();
// Browser errors go to Admin → Errors.
installErrorReporting();

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>
);
