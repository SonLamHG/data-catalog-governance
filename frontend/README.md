# AI20K Data Catalog — Frontend

Next.js 16 (App Router) + TypeScript + TailwindCSS v4 + shadcn/ui + Base UI.

## Quick start

```bash
# 1. Backend phải chạy trước
cd ../backend
uvicorn app.main:app --reload --port 8000
# (đảm bảo docker-compose up -d + alembic upgrade head + python scripts/seed.py)

# 2. Install + dev
cd ../frontend
npm install
npm run dev
# → http://localhost:3000
```

Đăng nhập demo:
- `steward@example.com` / `password123`
- `admin@example.com` / `password123`

## Scripts

| Script | Công dụng |
|--------|-----------|
| `npm run dev` | Dev server với HMR |
| `npm run build` | Production build |
| `npm run start` | Chạy production server |
| `npm run typecheck` | Check TypeScript toàn dự án |
| `npm run gen:api` | Sinh lại `src/types/api.ts` từ backend OpenAPI |
| `npm run lint` | ESLint |

## Stack

- **Framework**: Next.js 16 App Router, React 19
- **Styling**: TailwindCSS v4, shadcn/ui (Base UI primitives)
- **State**: Zustand (auth), TanStack Query (server state)
- **Forms**: React Hook Form + Zod
- **Icons**: lucide-react
- **API types**: openapi-typescript (auto-gen từ backend)
- **Auth**: JWT lưu trong localStorage, đính header `Authorization: Bearer <token>`, 401 → auto logout

## Cấu trúc

```
src/
  app/
    layout.tsx                    # Root layout (lang=vi, Toaster, QueryProvider)
    page.tsx                       # / → redirect /dashboard
    login/page.tsx                 # Màn login public
    (protected)/                   # Route group với AuthGuard
      layout.tsx                   # Sidebar + header
      dashboard/page.tsx           # Dashboard metric cards + breakdown
      catalog/page.tsx             # List catalog + filter sidebar
      catalog/[id]/page.tsx        # Detail 5 tabs
      violations/page.tsx          # Policy violations
  components/
    ui/                            # shadcn/ui primitives
    app/
      sidebar.tsx                  # Nav chính
      user-menu.tsx
      auth-guard.tsx               # Client-side route protection
      sensitivity-badge.tsx
      readiness-bar.tsx
      sensitivity-review-dialog.tsx
      readiness-review-dialog.tsx
      dataset-edit-dialog.tsx
    providers/query-provider.tsx
  lib/
    api.ts                         # fetch wrapper với JWT
    auth.ts                        # Zustand auth store + persist
    config.ts                      # API_BASE_URL, STORAGE_KEY
    endpoints.ts                   # Typed wrappers cho từng endpoint
    format.ts                      # Label tiếng Việt + color maps
    utils.ts                       # shadcn cn()
  types/api.ts                     # Auto-gen từ FastAPI OpenAPI
```

## Tính năng đã build (Tier 2 MVP+)

| Màn hình | Tính năng |
|----------|-----------|
| Login | RHF + Zod, default-fill demo credentials, toast feedback |
| Dashboard | 4 metric cards + 3 breakdown (source/sensitivity/readiness) + preview violations |
| Catalog | Filter sidebar (source/sensitivity/readiness/tags) + search + pagination + table |
| Dataset Detail | 5 tabs: Tổng quan · Schema · Readiness · Sensitivity · Lineage |
| Actions (steward) | AI chấm lại readiness · Review + override sensitivity · Review readiness · Sửa metadata |
| Violations | List + filter severity + link tới dataset |
| RBAC | Viewer/unauth không có button write, 401 tự redirect login |

## Khi backend đổi schema

```bash
# Backend phải đang chạy
npm run gen:api
npm run typecheck
```

## ENV

`.env.local`:
```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## Lưu ý kỹ thuật

- **Next.js 16** đổi `middleware.ts` → `proxy.ts` (chưa dùng — auth guard hiện chạy client-side trong layout)
- **shadcn/ui dùng Base UI** (không phải Radix). Composition dùng `render={<Component />}` thay vì `asChild`
- **Tailwind v4** — config nằm trong `src/app/globals.css` qua `@theme inline`, không có `tailwind.config.js`
