# Worklog

Ghi lại các quyết định kỹ thuật, phân công, và brainstorming của nhóm.

> Cập nhật **bất cứ khi nào** nhóm ra quyết định kỹ thuật quan trọng hoặc thay đổi hướng đi.

---

## Template

### Quyết định kỹ thuật

```markdown
### [ADR-N] Tiêu đề quyết định — DD/MM/YYYY

**Bối cảnh:** Vấn đề cần giải quyết là gì?

**Các lựa chọn đã xem xét:**
- Option A: ...
- Option B: ...

**Quyết định:** Chọn option nào và tại sao.

**Hệ quả:** Những gì bị ảnh hưởng / trade-off.
```

### Phân công

```markdown
### Sprint N — DD/MM → DD/MM/YYYY

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| | | | |
```

### Brainstorming

```markdown
### Brainstorm: [Chủ đề] — DD/MM/YYYY

**Câu hỏi:** ...

**Các ý tưởng:**
- Ý tưởng 1: ...
- Ý tưởng 2: ...

**Kết luận:** ...
```

---

## Ví dụ

### [ADR-1] Dùng TypeScript thay vì Python — 30/03/2026

**Bối cảnh:** Cả nhóm cần chọn 1 ngôn ngữ chính để xây dựng agent. Có 2 thành viên quen Python, 1 thành viên quen TypeScript.

**Các lựa chọn đã xem xét:**
- **Python**: Ecosystem ML tốt hơn, syntax đơn giản, thành viên quen hơn.
- **TypeScript**: Type safety, dễ refactor khi project lớn, nhiều library AI mới ra bản TS trước.

**Quyết định:** Chọn TypeScript vì project này focus vào agent architecture, không cần ML library nặng. Type safety sẽ giúp bắt lỗi sớm hơn khi codebase phình ra.

**Hệ quả:** 2 thành viên Python cần học TypeScript cơ bản (ước tính 1 tuần). Sẽ không dùng được `langchain` Python trực tiếp.

---

### [ADR-2] Lưu conversation history bằng file JSON — 03/04/2026

**Bối cảnh:** Agent cần nhớ context giữa các lần chạy. Cần chọn storage.

**Các lựa chọn đã xem xét:**
- **In-memory array**: Đơn giản nhất nhưng mất khi restart.
- **File JSON**: Persistent, không cần setup, dễ inspect bằng tay.
- **SQLite**: Có thể query, tốt cho production nhưng overkill cho prototype.
- **Redis**: Fast nhưng cần chạy thêm service.

**Quyết định:** File JSON cho giai đoạn prototype. Thiết kế interface `MemoryStore` để sau này swap sang SQLite không cần sửa logic agent.

**Hệ quả:** Không query được theo thời gian hay user. Chấp nhận được ở giai đoạn này.

---

### Sprint 1 — 31/03 → 06/04/2026

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| Setup TypeScript project + CI | Văn A | 01/04 | ✅ Xong |
| Implement agent loop cơ bản | Thị B | 02/04 | ✅ Xong |
| Tool: `search_web` (Brave API) | Văn C | 03/04 | ✅ Xong |
| Tool: `read_file`, `write_file` | Thị B | 05/04 | ✅ Xong |
| Conversation memory (JSON) | Văn A | 06/04 | ✅ Xong |
| README + setup docs | Văn C | 06/04 | ✅ Xong |

---

### Sprint 2 — 07/04 → 13/04/2026

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| Fix infinite loop: thêm `max_iterations` | Thị B | 08/04 | 🔄 Đang làm |
| Tool: `run_tests` (chạy pytest) | Văn C | 10/04 | ⏳ Chờ |
| Sliding window memory | Văn A | 09/04 | ⏳ Chờ |
| Demo prep + slides | Cả nhóm | 13/04 | ⏳ Chờ |

---

### Brainstorm: Tính năng cho demo — 05/04/2026

**Câu hỏi:** Demo tuần tới nên show gì để ấn tượng nhất trong 5 phút?

**Các ý tưởng:**
- **Ý tưởng 1 (Văn A):** Cho agent đọc 1 file Python có bug, tự fix, rồi chạy test để verify. Trực quan, dễ hiểu.
- **Ý tưởng 2 (Thị B):** Agent tự build 1 tính năng nhỏ từ mô tả bằng tiếng Việt. Show khả năng hiểu ngôn ngữ tự nhiên.
- **Ý tưởng 3 (Văn C):** Agent review PR, comment vào từng dòng code có vấn đề. Gần với use case thực tế nhất.

**Pros/Cons:**
| Ý tưởng | Pros | Cons |
|---|---|---|
| Fix bug | Dễ làm, chắc chắn chạy được | Ít "wow" hơn |
| Build từ mô tả | Ấn tượng nhất | Có thể fail nếu prompt phức tạp |
| Review PR | Thực tế, liên quan trực tiếp đến khóa học | Cần setup GitHub webhook |

**Kết luận:** Chọn ý tưởng 1 (fix bug) cho demo chính vì đảm bảo. Nếu còn thời gian sẽ show thêm ý tưởng 2 như bonus.

---

### Bug quan trọng: Tool call loop vô hạn — 04/04/2026

**Triệu chứng:** Agent gọi `search_web` liên tục không dừng khi tool trả về lỗi network.

**Root cause:** Không có stop condition khi tool raise exception. Agent nhận `"error": "timeout"` nhưng interpret là cần thử lại.

**Fix:** Thêm 2 điều kiện dừng:
1. `max_iterations = 10` — hard stop sau 10 vòng
2. Nếu tool trả về lỗi 3 lần liên tiếp → dừng và báo user

**Code thay đổi:** `src/agent.ts` lines 45-67

**Học được:** Luôn thiết kế stop condition trước khi implement retry logic.

---

## Nhật ký thực tế — Dự án A20K-153

**Thành viên:** Hoàng Sơn Lâm (Lâm), Hoàng Quốc Chung (Chung), Hoàng Quốc Hùng (Hùng)
**Khoảng thời gian:** 02/04/2026 → 16/05/2026 — 7 sprint × 1 tuần
**Tổng commit code (non-merge):** 110 commit · Lâm 66 · Chung 33 · Hùng 11

---

### [ADR-1] Backend stack: FastAPI + SQLAlchemy async + PostgreSQL 16 — 14/04/2026

**Bối cảnh:** Cần chọn stack backend cho data catalog với query metadata + AI inference song song. Yêu cầu: async I/O, ORM mạnh, ecosystem Python dễ gắn AI lib.

**Các lựa chọn đã xem xét:**
- **FastAPI + SQLAlchemy 2.0 async + PostgreSQL**: async native, type hints tốt, Swagger UI tự sinh.
- **Django + DRF**: quen nhưng async support còn non, ORM không async hoàn toàn.
- **Node/Express**: nhóm không chuyên TS, mất thời gian onboard.

**Quyết định:** FastAPI + SQLAlchemy async + PostgreSQL 16 (Docker, **map port 5433** để khỏi đụng Postgres local của thành viên).

**Hệ quả:** Phải dùng `psycopg` async driver. Test phải async (`pytest-asyncio`). Connection string cố định `postgresql+psycopg://postgres:postgres@localhost:5433/ai20k`. Commit 96d6eeb.

---

### [ADR-2] Auth: JWT HS256 (24h) + RBAC 3-tier — 14/04/2026

**Bối cảnh:** API có endpoint nhạy cảm (chỉnh sensitivity, xem PII, chấm readiness). Cần phân quyền chứ không thể "ai login cũng xem".

**Các lựa chọn đã xem xét:**
- **OAuth 2.0 full flow**: chuẩn nhất nhưng setup nặng cho prototype.
- **JWT HS256 self-signed**: đơn giản, đủ cho 1 backend.
- **Session cookie + Redis**: cần thêm Redis service.

**Quyết định:** JWT HS256, expiry 24h, secret trong `.env`. 3 role: `admin`, `data_steward`, `viewer`. Dùng dependency `require_role(...)` ở `api/deps.py`. Commit b632148.

**Hệ quả:** Không revoke được token giữa chừng (chấp nhận được cho prototype). Khi cần SSO → mở rộng ở [[adr-8-oauth-sso]].

---

### [ADR-3] AI services dùng OpenAI client wrapper — 14/04/2026

**Bối cảnh:** 3 AI service (enrichment metadata, sensitivity classification, readiness assessment) đều cần gọi LLM. Cần 1 layer chung để swap model + chuẩn hoá retry/log/parse.

**Các lựa chọn đã xem xét:**
- **Gọi trực tiếp `openai` SDK trong service**: lặp code, khó test, khó swap.
- **Wrapper riêng `OpenAIClient` ở [ai/clients/openai_client.py](backend/app/ai/clients/openai_client.py)**: 1 chỗ retry/log/parse, service chỉ gọi method.
- **LangChain**: quá nặng, dependency lớn cho nhu cầu hiện tại.

**Quyết định:** Wrapper riêng — đơn giản, kiểm soát prompt + response schema bằng Pydantic. Commit 7269a30.

**Hệ quả:** Khi đổi sang Claude/Gemini sẽ sửa wrapper, service layer không đổi. Sau này gắn cost tracking ([[adr-12-policy-rules-llm]] sprint 7) cũng add 1 chỗ.

---

### [ADR-4] Sensitivity classifier theo ISO/IEC 27001 / 27002 / 27701 / 38505-1 — 24/04/2026

**Bối cảnh:** Bản đầu (a547d85, 18/04) Chung làm dựa trên label tự định nghĩa → khó argument với stakeholder enterprise và EU reviewer.

**Các lựa chọn đã xem xét:**
- **Label tự định nghĩa** (Public/Internal/Confidential/Restricted): dễ giải thích nhưng không match khung khách hàng.
- **ISO/IEC 27001 + 27002 + 27701 + 38505-1**: combo khung security + privacy + data governance. Có sẵn category PII/PHI.

**Quyết định:** Refactor classifier emit label + reference clause theo 4 chuẩn ISO. Commit 008b4f1.

**Hệ quả:** Output dài hơn nhưng audit team đọc được. Prompt phải feed các ISO clause vào context → tốn token (kết hợp với [[adr-12-policy-rules-llm]] để tracking).

---

### [ADR-5] AI-Readiness V2: schema mới + measure registry — 29/04/2026

**Bối cảnh:** V1 chấm 1 điểm tổng → không trace được "vì sao 6.5/10". Cần break-down theo pillar + measure để chấm lặp lại được và biểu diễn lifecycle (Raw → Curated → Production).

**Các lựa chọn đã xem xét:**
- **Patch V1** thêm field con: ngại migration, schema đã ngấm vào FE/BE/audit log.
- **V2 schema mới** chạy song song V1: tốn công nhưng V1 giữ cho dataset cũ, V2 cho dataset mới.

**Quyết định:** V2 schema riêng + `measure_registry` (drift / volume / reproducibility / DPIA / lineage / lifecycle stage / veto rules). Seeding script gieo bộ measure mặc định. Commit 42756e7.

**Hệ quả:** FE có `ReadinessV2Tab` riêng, toggle V1/V2. Rename "Chấm AI" → "Chấm tự động" (b433190) để user không hiểu nhầm là AI tự decide. Kéo theo [[adr-6-iso-5259]].

---

### [ADR-6] Tự đánh giá theo ISO/IEC 5259 conformance — 30/04/2026

**Bối cảnh:** Cần document chứng minh AI-Readiness V2 align với chuẩn quốc tế cho ML data quality. ISO 5259 là khung mới ra cho AI data.

**Các lựa chọn đã xem xét:**
- **Bỏ qua, làm "chuẩn riêng"**: rủi ro khi demo với stakeholder enterprise.
- **Self-assessment ISO/IEC 5259**: map từng measure V2 vào clause ISO, document riêng trong repo.

**Quyết định:** Tạo ISO/IEC 5259 self-assessment doc. Coupling với [[adr-5-readiness-v2]] (measure registry). Commit 905276e.

**Hệ quả:** Mọi measure mới phải nêu rõ map sang clause ISO 5259. Phần "ML readiness measures for drift, reproducibility, and volume" (9af03d7) được thiết kế bám sát ISO 5259.

---

### [ADR-7] Multi-language (i18n) cho frontend — 28/04/2026

**Bối cảnh:** Stakeholder Việt + reviewer quốc tế. UI ban đầu chỉ tiếng Anh.

**Quyết định:** Setup i18n FE (vi/en). Localization key cho schema, lineage, readiness tab. Commit c320ba4.

**Hệ quả:** Phải maintain 2 file dictionary. Nhiều fix follow-up: reload effect (0696d6c), multi-language bug (3aa105b), prune i18n keys khi drop UI (a1ee9ec).

---

### [ADR-8] Auth nâng cấp: Google OAuth + SSO — 05–06/05/2026 {#adr-8-oauth-sso}

**Bối cảnh:** Demo cho team external — họ không muốn tạo account riêng. JWT local-only đã cũ.

**Quyết định:** Thêm Google OAuth (742ed91) + flow SSO (0e78901). Vẫn giữ JWT internal sau khi OAuth callback (kế thừa [[adr-2-jwt-rbac]]).

**Hệ quả:**
- Update Dockerfile để inject `GOOGLE_CLIENT_ID/SECRET` (cab8339).
- Edge case: admin tự deactivate tài khoản → thêm guard (fa72cfb).
- Toast UX khi tài khoản Google bị deactivate (3b9375c).

---

### [ADR-9] Async readiness assessment dùng Celery — 07/05/2026

**Bối cảnh:** Sync call readiness assessment với LLM mất 30–60s → FE timeout. User register dataset xong phải đợi mới thấy điểm.

**Các lựa chọn đã xem xét:**
- **HTTP long-polling**: đơn giản nhưng FE phức tạp.
- **Celery + Redis broker**: chuẩn, có job status, retry built-in.
- **`BackgroundTask` FastAPI**: mất khi container restart.

**Quyết định:** Celery + Redis. Endpoint trả `job_id` ngay, FE poll `/jobs/{id}`. Commit b5152b7.

**Hệ quả:** Thêm service Redis vào `docker-compose`. Khi register dataset (Connector flow [[adr-10-connector]]) auto-fire scoring (0cbdfb0) — user không cần bấm "chấm điểm".

---

### [ADR-10] Connector pattern (Phase 1 / 4 / 5) + secret store — 07/05/2026 {#adr-10-connector}

**Bối cảnh:** Đến giai đoạn này dataset đều import bằng CSV. Cần kết nối live data warehouse (Postgres/MySQL) để metadata fresh.

**Quyết định:** Chia 5 phase, gộp release trong 1 ngày:
- **Phase 1** — register dataset từ live source + lifecycle (60afe45, 4ea49c8)
- **Phase 4** — secret store + DSN encryption + migration (fdebd82)
- **Phase 5** — scheduled crawler + health check (aaf9f0c)
- Bonus — `list_tables` + auto-fire scoring khi register (0cbdfb0), Olist warehouse seed cho demo (0419607)

**Hệ quả:** Secret không bao giờ lưu plain text. Crawler chạy nền → cần monitoring (chưa làm). Connection edit dialog (9b09757) cho phép sửa DSN mà không phải xoá đăng ký lại.

---

### [ADR-11] HITL workflow + AI advisor advisory-only — 16/05/2026 {#adr-11-hitl-advisor}

**Bối cảnh:** Khi LLM chấm sensitivity hoặc duyệt access request, không thể để AI tự decide với field PII/Restricted. Cần human-in-the-loop.

**Quyết định:**
- HITL: review queue + reject path trong dialog (98ec910).
- AI advisor (4cb22fd): **chỉ gợi ý** approve/reject kèm reason + confidence, **không tự duyệt**. Reviewer (steward/admin) bấm nút cuối.
- AI evidence + confidence hiển thị inline trong sensitivity review (81cb687).

**Hệ quả:** Quy ước cả nhóm — bất cứ AI recommendation nào ảnh hưởng quyền truy cập → bắt buộc advisory-only. Sau đó drop UI review queue dùng thử (a1ee9ec) + prune i18n keys khi quyết định approach khác.

---

### [ADR-12] Policy rules + dataset auto-evaluated bằng LLM — 10/05/2026 {#adr-12-policy-rules-llm}

**Bối cảnh:** Stakeholder muốn rule kiểu "dataset có PII + không có DPIA → cảnh báo Restricted". Hard-code không scale.

**Quyết định:** Policy rules management (7464a45) — rule lưu DB, LLM chấm dataset theo rules. Migration merge policy rules vào enrichment heads (1ca37fa) để khỏi duplicate logic.

**Hệ quả:** Mỗi lần đăng ký dataset → LLM tự đánh giá theo policy rules → ghi vào evaluation table. Policy rules UI chưa hoàn thiện trong Sprint 6 — để Sprint 8.

---

## Phân công theo Sprint

### Sprint 1 — 02/04 → 08/04/2026 · Setup & MVP scope

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| MVP scope document | Hùng | 07/04 | ✅ |
| Product Canvas AI20K-153 | Lâm | 08/04 | ✅ |

---

### Sprint 2 — 09/04 → 15/04/2026 · Backend foundation + AI services

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| Convert .docx → .md + setup docs | Chung | 11/04 | ✅ |
| `log_manual.py` + log hooks | Chung | 11/04 | ✅ |
| Agent CLI hỗ trợ OpenAI API | Lâm | 11/04 | ✅ |
| API contract + ER diagram + prompt templates | Lâm | 13/04 | ✅ |
| Init backend (FastAPI + SQLAlchemy + PostgreSQL) | Lâm | 14/04 | ✅ |
| Dataset CRUD + CSV import + pagination | Lâm | 14/04 | ✅ |
| 3 AI services (enrichment / classification / readiness) | Lâm | 14/04 | ✅ |
| Readiness + LLM + RBAC + audit log | Lâm | 14/04 | ✅ |
| Setup ai-log cho codex | Chung | 14/04 | ✅ |

---

### Sprint 3 — 16/04 → 22/04/2026 · Production deploy + sensitivity baseline + metadata generation

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| Production env (Docker + CORS + deploy script) | Lâm | 17/04 | ✅ |
| Frontend + production deploy config | Lâm | 18/04 | ✅ |
| Nginx reload step + adjust deploy step | Lâm | 18/04 | ✅ |
| Setup sensitivity classifier baseline | Chung | 18/04 | ✅ |
| Filtering + charting cho catalog + dashboard | Lâm | 19/04 | ✅ |
| Setup + test metadata generation | Hùng | 21/04 | ✅ (sau 1 revert) |
| Update hooks ×2 | Hùng | 21/04 | ✅ |
| Route tests + fix `ValueError → 404` | Chung | 21/04 | ✅ |

---

### Sprint 4 — 23/04 → 29/04/2026 · Lineage + i18n + Claude skills + Readiness V2 schema

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| Sensitivity classifier theo ISO/IEC 27001/27002/27701/38505-1 | Chung | 24/04 | ✅ |
| Lineage graph + list components (FE) | Lâm | 25/04 | ✅ |
| Lineage edge metadata + API endpoints (BE) | Lâm | 25/04 | ✅ |
| Dockerfile BuildKit cache mounts | Lâm | 25/04 | ✅ |
| Mark deploy/setup scripts executable | Lâm | 25/04 | ✅ |
| Refactor metadata service align core backend | Hùng | 28/04 | ✅ |
| Fix 3 recommended areas từ Phoenix | Hùng | 28/04 | ✅ |
| CSV import page + RBAC | Lâm | 28/04 | ✅ |
| Refactor UI components | Lâm | 28/04 | ✅ |
| Chart components + dropdown grouping cho user menu | Lâm | 28/04 | ✅ |
| Setup multi-language (i18n) | Chung | 28/04 | ✅ |
| 3 Claude skills: `prd-to-screens` / `ui-pattern` / `tcr-apply` | Chung | 29/04 | ✅ |
| GUIDELINE.md + PRD.md | Chung | 29/04 | ✅ |
| Update sensitivity classification | Chung | 29/04 | ✅ |
| Readiness V2 schema + measure registry + seeding | Lâm | 29/04 | ✅ |
| Readiness V2: profile selection + assessment + pillar cards | Lâm | 29/04 | ✅ |

---

### Sprint 5 — 30/04 → 06/05/2026 · Readiness V2 UI suite + Google OAuth/SSO

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| DPIA dialog + readiness history components | Lâm | 30/04 | ✅ |
| ML readiness measures (drift / reproducibility / volume) | Lâm | 30/04 | ✅ |
| ISO/IEC 5259 self-assessment doc | Lâm | 30/04 | ✅ |
| Wire AI-Readiness V2 vào production deploy | Lâm | 30/04 | ✅ |
| Fix webpack cache bust khi đổi `NEXT_PUBLIC_*` | Lâm | 30/04 | ✅ |
| 5 component: AssessmentDelta / LifecycleStepper / MeasureLabel / ScoreRing / TierBadge | Lâm | 30/04 | ✅ |
| LifecycleStepper + ScoreRing integration | Lâm | 30/04 | ✅ |
| VetoBanner + HistorySparkline | Lâm | 30/04 | ✅ |
| ComplianceSummary + overall status badge | Lâm | 30/04 | ✅ |
| V2 overview score + framework selection refactor | Lâm | 30/04 | ✅ |
| Localization schema + lineage tab, DatasetDetail enhance | Lâm | 01/05 | ✅ |
| Rename "Chấm AI" → "Chấm tự động" | Lâm | 01/05 | ✅ |
| MeasureLabel + ProfileSelector responsive | Lâm | 02/05 | ✅ |
| OAuth Google | Chung | 05/05 | ✅ |
| UI login page + manage user | Chung | 05/05 | ✅ |
| Fix multi-language | Chung | 05/05 | ✅ |
| Remove LineageImpactView, consolidate lineage graph | Lâm | 05/05 | ✅ |
| SSO login flow | Chung | 06/05 | ✅ |
| Guard admin không tự deactivate chính mình | Chung | 06/05 | ✅ |
| Toast UX Google account deactivated | Chung | 06/05 | ✅ |
| Update Docker cho Google OAuth | Chung | 06/05 | ✅ |
| Report flow documentation + ảnh | Lâm | 06/05 | ✅ |

---

### Sprint 6 — 07/05 → 13/05/2026 · Connector phases + Celery + Warehouse + Viewer flow + Policy rules

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| Phase 1 Connector — register dataset từ live source | Lâm | 07/05 | ✅ |
| Connection lifecycle + health-check | Lâm | 07/05 | ✅ |
| Phase 4 — secret store + DSN encryption + migration | Lâm | 07/05 | ✅ |
| Phase 5 — scheduled crawler + task scheduling | Lâm | 07/05 | ✅ |
| Async readiness + Celery + job status tracking | Lâm | 07/05 | ✅ |
| Connection edit dialog + last crawl summary | Lâm | 07/05 | ✅ |
| Warehouse seeding (Olist) + Docker support | Lâm | 07/05 | ✅ |
| `list_tables` + auto-fire scoring khi register | Lâm | 07/05 | ✅ |
| Sensitivity classification flow | Chung | 07/05 | ✅ |
| Dataset deletion + cascading + UI confirmation | Lâm | 08/05 | ✅ |
| Demo warehouse config + backfill readiness denormalization | Lâm | 08/05 | ✅ |
| Upload help sections | Lâm | 08/05 | ✅ |
| Connection help + step-by-step + security notes | Lâm | 09/05 | ✅ |
| Setup Viewer flow cho enduser | Chung | 09/05 | ✅ |
| Manage role | Chung | 09/05 | ✅ |
| Redirect after viewer login | Chung | 09/05 | ✅ |
| Fix metadata tab + UX | Hùng | 09/05 | ✅ |
| Enable full metadata | Hùng | 10/05 | ✅ |
| Policy rules management + dataset LLM auto-eval | Hùng | 10/05 | ✅ |
| Migration: merge policy rules + enrichment heads | Lâm | 10/05 | ✅ |
| Fix TypeScript errors FE (×2) | Chung | 10/05 | ✅ |
| Viewer cần request access để xem metadata | Chung | 10/05 | ✅ |
| Enhance error handling + readiness check trong dialog | Lâm | 11/05 | ✅ |
| Refactor readiness lifecycle states (×2) | Lâm | 12/05 | ✅ |
| Remove API keys management | Lâm | 12/05 | ✅ |
| Review sensitivity | Chung | 12/05 | ✅ |
| Dashboard pending review metrics | Lâm | 13/05 | ✅ |
| Dataset preview + masking service | Lâm | 13/05 | ✅ |
| Benchmark | Chung | 13/05 | ✅ |

---

### Sprint 7 — 14/05 → 16/05/2026 · Token tracking + HITL + AI advisor + UI trim

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| Tracking usage token + price (LLM cost) | Chung | 14/05 | ✅ |
| Fix CSV emit UTF-8 BOM (Excel mở tiếng Việt) | Lâm | 16/05 | ✅ |
| Sensitivity review: surface AI evidence + confidence inline | Lâm | 16/05 | ✅ |
| Stateless `suggest-metadata` endpoint | Lâm | 16/05 | ✅ |
| AI generate button + CSV sample templates | Lâm | 16/05 | ✅ |
| HITL: reject path + pending review queue page | Lâm | 16/05 | ✅ |
| AI recommendation advisor (advisory only) | Lâm | 16/05 | ✅ |
| Refactor connect/import — minimal trim style Linear/Stripe | Lâm | 16/05 | ✅ |
| Drop sensitivity review queue UI + prune i18n keys | Lâm | 16/05 | ✅ |

---

## Brainstorm & Bug log

### Brainstorm: Chuyển Readiness V1 → V2 — 29/04/2026

**Câu hỏi:** V1 chấm 1 điểm tổng → không trace được "vì sao 6.5/10". Có nên patch V1 hay build V2 mới?

**Pros / Cons:**
| Approach | Pros | Cons |
|---|---|---|
| Patch V1 thêm field con | Không phải migrate FE | Schema cũ ngấm vào audit log + nhiều module, dễ vỡ |
| V2 schema mới song song | Trace được theo pillar + measure, không vỡ V1 | Maintain 2 hệ, FE phải có 2 tab |

**Kết luận:** V2 schema riêng, V1 giữ cho dataset cũ. Đổi label UI từ "Chấm AI" → "Chấm tự động" để user không hiểu nhầm V2 là AI tự auto-decide. Xem [[adr-5-readiness-v2]].

---

### Bug: Webpack cache không refresh khi đổi `NEXT_PUBLIC_*` — 30/04/2026

**Triệu chứng:** Đổi `NEXT_PUBLIC_API_URL` trong `.env.production` rồi rebuild → FE production vẫn gọi URL cũ.

**Root cause:** Next.js inline `NEXT_PUBLIC_*` vào bundle compile-time. Webpack cache key không bao gồm hash các env này → cache hit dù env thay đổi.

**Fix:** Bust cache key dựa trên hash các `NEXT_PUBLIC_*` (commit df12ea6).

**Học được:** Mỗi giá trị env compile-time inline vào bundle → phải là một phần của cache key.

---

### Bug: Metadata generation phải rollback rồi làm lại — 21/04/2026

**Triệu chứng:** Setup ban đầu (f427046) chạy được nhưng phá structure module enrichment hiện có → revert (42d49e0).

**Fix:** Làm lại với approach align metadata service vào core backend (4182a36). Sang Sprint 4 (28/04) Hùng tiếp tục refactor metadata service align core backend (3df833b).

**Học được:** Khi PR tạo service mới mà đụng module được nhiều người dùng → coordinate với owner module trước. Refactor unilateral mất nhiều thời gian hơn 10 phút align trước.

---

### Bug: Admin tự deactivate chính mình → khoá luôn cả hệ thống — 06/05/2026

**Triệu chứng:** Admin duy nhất bấm "deactivate" trên chính tài khoản mình → mất quyền vào app, không còn ai thao tác user/role.

**Fix:**
- Guard ở BE: nếu user là admin cuối cùng → return 400 (fa72cfb).
- Toast UX báo "Google account deactivated" khi gặp lỗi đăng nhập sau (3b9375c).

**Học được:** Mỗi action destructive trên user/role phải check "is this the last admin/owner?". Pattern nên apply cho dataset deletion + policy rule deletion về sau.

---

### Brainstorm: AI recommendation cho access request — advisory hay auto-approve? — 16/05/2026

**Câu hỏi:** Khi viewer request access vào dataset có PII → có nên cho LLM auto-approve nếu lý do hợp lý không?

**Pros / Cons:**
| Approach | Pros | Cons |
|---|---|---|
| Auto-approve | Nhanh, ít việc cho steward | Nguy hiểm: LLM nhầm 1 lần là leak PII; vi phạm compliance |
| Advisory only | Steward duyệt cuối, có gợi ý approve/reject + reason + confidence | Chậm hơn nhưng đúng compliance |

**Kết luận:** **Advisory only** (4cb22fd). LLM gợi ý + đưa evidence + confidence score. Steward bấm nút cuối. Quy ước cả nhóm: mọi AI recommendation ảnh hưởng quyền truy cập → advisory-only. Xem [[adr-11-hitl-advisor]].

---

### Bug: TypeScript errors khi thêm role Viewer — 10/05/2026

**Triệu chứng:** Sau khi setup Viewer flow (f8a8019), FE build fail vì TS errors lan diện rộng. Union type `UserRole` đổi → switch/case ở 5 module không exhaustive.

**Fix:** 2 commit liên tiếp (9321964 — FE TypeScript errors; 2894b39 — TS bug).

**Học được:** Khi thêm member vào union type → dùng `assertNever` (exhaustiveness check) để compile-time bắt mọi switch/case còn thiếu. Lần sau: 1 PR cho schema role, 1 PR cho flow — tách ra để fail nhanh.
