# ── Stage 1: build ────────────────────────────────────────────────────────────
FROM node:20-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Declare build-time arg so Railway can inject VITE_API_BASE_URL at build time
ARG VITE_API_BASE_URL
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
ARG VITE_WS_URL
ENV VITE_WS_URL=$VITE_WS_URL
# The marketing page's contact address; the line is hidden when unset.
ARG VITE_CONTACT_EMAIL
ENV VITE_CONTACT_EMAIL=$VITE_CONTACT_EMAIL
# Type-check, then build (package.json "build"): a type error fails the
# deploy instead of shipping. It used to run vite alone, and 41 errors built up.
RUN npm run build

# ── Stage 2: serve ────────────────────────────────────────────────────────────
FROM node:20-alpine
WORKDIR /app
COPY --from=builder /app/dist ./dist
RUN npm install -g serve
EXPOSE 3000
# PORT is injected by Railway at runtime; fall back to 3000 locally
CMD ["sh", "-c", "serve -s dist -l ${PORT:-3000} --no-clipboard"]
