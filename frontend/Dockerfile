# syntax=docker/dockerfile:1.7
# Multi-stage Dockerfile for Next.js 16 frontend (standalone output)

# ---------- Stage 1: deps ----------
FROM node:22-alpine AS deps
WORKDIR /app

# Install deps với npm ci (lockfile-driven, reproducible).
# BuildKit cache mount giữ npm download cache giữa các build → tránh tải lại
# toàn bộ tarball khi package-lock.json đổi.
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci --no-audit --no-fund

# ---------- Stage 2: builder ----------
FROM node:22-alpine AS builder
WORKDIR /app

# Build-time API URL (baked vào client bundle qua NEXT_PUBLIC_*)
# Mặc định empty → client dùng relative URL → đi qua nginx proxy
ARG NEXT_PUBLIC_API_URL=""
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL

# AI-Readiness v2 feature flag — bake vào client bundle
# true: hiển thị tab Readiness v2 (Pillars/Compliance/ML+Drift) trong catalog detail
# false (default): giữ tab Readiness v1 legacy
ARG NEXT_PUBLIC_READINESS_V2="false"
ENV NEXT_PUBLIC_READINESS_V2=$NEXT_PUBLIC_READINESS_V2

ARG NEXT_PUBLIC_GOOGLE_CLIENT_ID=""
ENV NEXT_PUBLIC_GOOGLE_CLIENT_ID=$NEXT_PUBLIC_GOOGLE_CLIENT_ID

COPY --from=deps /app/node_modules ./node_modules
COPY . .

# Disable telemetry khi build trong CI/Docker
ENV NEXT_TELEMETRY_DISABLED=1

# Cache mount cho .next/cache giữ webpack/SWC artifacts giữa builds.
# CACHE INVALIDATION: webpack5 persistent cache KHÔNG track DefinePlugin
# replacement values → đổi NEXT_PUBLIC_* không tự bust cache → bundle cũ
# vẫn được reuse dù ARG mới đã pass đúng vào image.
# Workaround: include env values vào cache `id` → mỗi tổ hợp env có cache
# riêng, đổi env = hit miss = re-compile module bị ảnh hưởng.
RUN --mount=type=cache,target=/app/.next/cache,id=nextjs-${NEXT_PUBLIC_API_URL}-${NEXT_PUBLIC_READINESS_V2}-${NEXT_PUBLIC_GOOGLE_CLIENT_ID} \
    npm run build

# ---------- Stage 3: runner ----------
FROM node:22-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV PORT=3000
ENV HOSTNAME=0.0.0.0

# Tạo user non-root (nextjs:nodejs)
RUN addgroup --system --gid 1001 nodejs \
    && adduser --system --uid 1001 nextjs

# Copy standalone output
COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs

EXPOSE 3000

# Healthcheck: Next.js server phải trả 200 trên /login
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD wget -q --spider http://127.0.0.1:3000/login || exit 1

CMD ["node", "server.js"]
