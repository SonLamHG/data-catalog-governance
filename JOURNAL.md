# Weekly Journal

Ghi lại hành trình xây dựng sản phẩm mỗi tuần — những gì đã làm, học được gì, AI giúp như thế nào.

> **Cập nhật mỗi cuối tuần** (trước khi tạo PR). Không cần dài, chỉ cần thật.

---

## Template

```markdown
## Tuần N — DD/MM/YYYY

### Đã làm
-

### Khó nhất tuần này
-

### AI tool đã dùng
| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | | |

### Học được
-

### Nếu làm lại, sẽ làm khác
-

### Kế hoạch tuần tới
-
```

---

## Ví dụ

### Tuần 1 — 31/03/2026

**Thành viên:** Nguyễn Văn A, Trần Thị B, Lê Văn C

#### Đã làm
- Setup project TypeScript + cấu hình `.env`
- Xây dựng agent loop cơ bản: nhận input → gọi Claude API → in output
- Thêm tool `search_web` đầu tiên (dùng Brave Search API)
- Viết README cho repo nhóm

#### Khó nhất tuần này
- Tool call response của Claude trả về sai format — mất 2 tiếng debug mới phát hiện ra thiếu `"type": "tool_result"` trong message history.
- Lần đầu dùng TypeScript nên type error khá nhiều, phải học cách dùng `as` và generic.

#### AI tool đã dùng
| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Giải thích Anthropic tool use API, debug message format | Giải quyết được bug trong 15 phút |
| Cursor | Autocomplete TypeScript types | Tiết kiệm khoảng 30% thời gian gõ |

#### Học được
- Tool use trong Claude hoạt động theo vòng lặp: model gọi tool → app trả kết quả → model tiếp tục. Cần giữ đúng message history.
- `zod` rất hữu ích để validate tool input schema.
- Nên đặt timeout cho API call ngay từ đầu, không để sau mới thêm.

#### Nếu làm lại, sẽ làm khác
- Setup TypeScript strict mode ngay từ đầu thay vì thêm sau (refactor mệt hơn).
- Viết unit test cho `parseToolCall()` trước khi tích hợp vào agent loop.

#### Kế hoạch tuần tới
- Thêm tool `read_file` và `write_file`
- Implement memory: lưu conversation history vào file JSON
- Thử chạy agent giải 1 bài tập thực tế

---

### Tuần 2 — 07/04/2026

**Thành viên:** Nguyễn Văn A, Trần Thị B, Lê Văn C

#### Đã làm
- Thêm tool `read_file`, `write_file`, `list_dir`
- Agent có thể tự đọc file trong repo và đề xuất refactor
- Implement conversation memory: lưu 20 message gần nhất
- Thử nghiệm: cho agent tự fix 3 bug đơn giản → thành công 2/3

#### Khó nhất tuần này
- Memory bị lỗi khi conversation quá dài (vượt context window). Phải implement sliding window: chỉ giữ system prompt + 20 message gần nhất.
- Agent đôi khi loop vô hạn khi tool trả lỗi — chưa có stop condition tốt.

#### AI tool đã dùng
| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Thiết kế sliding window memory, review code agent loop | Phát hiện thêm edge case khi tool throw exception |
| Gemini CLI | So sánh approach lưu memory: file JSON vs SQLite | Tư vấn dùng JSON cho prototype, SQLite khi cần query |

#### Học được
- Context window là resource có hạn — cần thiết kế memory strategy từ sớm.
- Stop condition quan trọng không kém gì agent logic: `max_iterations`, `no_new_tool_calls`, `explicit_done`.
- AI agent review code của mình rất có ích: Claude Code tìm ra 2 potential null pointer mà mình bỏ sót.

#### Nếu làm lại, sẽ làm khác
- Viết interface `Memory` trước, rồi implement sau — thay vì hard-code array từ đầu.
- Log tất cả tool call ra file ngay từ đầu để debug dễ hơn.

#### Kế hoạch tuần tới
- Fix vòng lặp vô hạn: thêm `max_iterations = 10`
- Thêm tool `run_tests` để agent tự kiểm tra code sau khi sửa
- Demo cho instructor cuối tuần

---

## Nhật ký thực tế — Dự án A20K-153

**Thành viên:** Hoàng Sơn Lâm, Hoàng Quốc Chung, Hoàng Quốc Hùng
**Khoảng:** 02/04/2026 → 16/05/2026 — 7 tuần

---

### Tuần 1 — 02/04 → 08/04/2026 · Setup & MVP scope

**Thành viên hoạt động:** Hùng, Lâm

#### Đã làm
- **Hùng:** Viết MVP scope document — chốt 4 use case chính: AI metadata enrichment, sensitivity classification, AI-readiness assessment, lineage tracking.
- **Lâm:** Soạn Product Canvas AI20K-153 — pain points / value proposition / target user (data steward + ML engineer).

#### Khó nhất tuần này
- Lock scope MVP với nhóm. Ban đầu định làm cả lineage real-time + cost tracking → cắt còn 4 use case, để 2 cái còn lại làm phase sau (cost tracking về sau làm thật ở Tuần 7).

#### AI tool đã dùng
| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Brainstorm use case ưu tiên, review MVP scope | Cắt được 2 use case ngoài MVP. AI logging hook đã có sẵn từ starter. |
| ChatGPT | Tham khảo template Product Canvas | Lấy được skeleton, sau đó customize bằng tay. |

#### Học được
- MVP scope mà liệt kê >5 use case ưu tiên ngang nhau = không có ưu tiên. Phải có 1 use case "must" và các use case khác là "if time".
- Setup AI logging hook ngay từ tuần đầu giúp commit về sau có trace prompt → giảm áp lực phải nhớ "đã hỏi AI gì khi build feature này".

#### Nếu làm lại, sẽ làm khác
- Viết MVP scope dưới dạng user story + acceptance criteria thay vì mô tả tính năng — sẽ giảm tranh cãi về "đã coi tính năng X xong chưa" sau này.

#### Kế hoạch tuần tới
- Lâm: init backend FastAPI + SQLAlchemy + ER schema, implement 3 AI service.
- Chung: setup ai-log hook cho codex (Claude Code) + viết docs base.

---

### Tuần 2 — 09/04 → 15/04/2026 · Backend foundation + AI services

**Thành viên hoạt động:** Lâm, Chung

#### Đã làm
- **Lâm:** Init backend đầy đủ — FastAPI + SQLAlchemy async + PostgreSQL 16 (Docker, port 5433). Setup dataset CRUD + CSV import + pagination. Implement 3 AI service: enrichment metadata / sensitivity classification / readiness assessment. Tích hợp LLM vào readiness + thêm RBAC 3-tier (admin / data_steward / viewer) + audit log.
- **Lâm:** Update agent CLI hỗ trợ song song Claude và OpenAI (auto-detect theo prefix model). Tạo API contract + ER diagram + prompt templates + sample datasets.
- **Chung:** Convert tài liệu .docx → .md (BCS handoff). Viết `log_manual.py` để log thủ công khi cần. Setup ai-log cho codex.

#### Khó nhất tuần này
- Quyết định async hay sync ORM. SQLAlchemy 2.0 async API mới, syntax `select().where()` khác hẳn 1.x. Mất 1 buổi đọc lại docs + viết demo nhỏ trước khi áp.
- Đảm bảo RBAC vừa decorator-style (`require_role`) vừa test dễ. Cuối cùng dùng dependency injection trong FastAPI.

#### AI tool đã dùng
| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Generate skeleton FastAPI + SQLAlchemy async, suggest layered structure (routes → services → repos) | Tiết kiệm ~1 ngày setup |
| Claude API (Opus) | Thiết kế prompt template cho 3 AI service | Lấy được template JSON-output có schema validation |
| OpenAI (GPT-4) | Generate sample dataset metadata để seed | Có 10 dataset mẫu để test ngay |

#### Học được
- Layered architecture (Routes → Services → Repositories → Models) làm test dễ hơn — service không phụ thuộc FastAPI nên test thuần Python.
- LLM output JSON phải có Pydantic schema validate tại wrapper. Nếu để service tự parse → mỗi service tự bắt edge case → lặp code.
- Audit log nên ghi cả input + output của AI service ngay từ đầu, không chờ "có vấn đề mới thêm".

#### Nếu làm lại, sẽ làm khác
- Setup `pytest-asyncio` fixture cho test DB session ngay từ commit init, thay vì cuối tuần mới thêm. Refactor test sau khi đã có ~10 endpoint khá mất công.
- Viết 1 prompt template chung (Jinja2-style) cho 3 AI service thay vì hard-code trong từng service.

#### Kế hoạch tuần tới
- Lâm: setup production env (Docker + nginx + CORS + deploy script).
- Chung: sensitivity classifier baseline + route tests.
- Hùng: setup metadata generation service.

---

### Tuần 3 — 16/04 → 22/04/2026 · Production deploy + sensitivity baseline + metadata generation

**Thành viên hoạt động:** Lâm, Chung, Hùng

#### Đã làm
- **Lâm:** Production environment hoàn chỉnh — Docker compose + CORS config + deploy script + nginx reload step. Tạo frontend skeleton + deploy config. Thêm filtering + charting cho catalog & dashboard page.
- **Chung:** Setup sensitivity classifier baseline (label tự định nghĩa, chưa theo ISO). Thêm route test + fix `ValueError → 404` cho classifier.
- **Hùng:** Setup metadata generation service. Bị revert 1 lần do phá structure → làm lại. Update hooks (×2).

#### Khó nhất tuần này
- **Metadata generation rollback** (Hùng): Approach đầu tiên (f427046) phá module enrichment → revert (42d49e0) → làm lại (4182a36). Tốn 1 ngày vì coordinate với Lâm về interface chung.
- CORS lúc deploy production: dev mode chấp nhận `*`, prod yêu cầu allowlist domain cụ thể, mất nửa ngày fix.

#### AI tool đã dùng
| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Generate Dockerfile + nginx config, review CORS allowlist | Bắt được 2 misconfig: thiếu `Access-Control-Expose-Headers`, scheme khác nhau giữa FE/BE |
| Claude Code | Pair-debug khi rollback metadata service | Dùng `git revert` thay vì `reset --hard` → nhóm học được workflow rollback an toàn |

#### Học được
- Trước khi PR vào module người khác đang dùng → coordinate với owner module. Refactor unilateral mất nhiều thời gian hơn nhiều so với 10 phút align trước.
- CORS production phải allowlist cụ thể từ ngày đầu — không chờ đến lúc deploy mới fix.
- Route test trả `ValueError` thì FastAPI mặc định 500. Phải wrap thành `HTTPException(404)` ở handler.

#### Nếu làm lại, sẽ làm khác
- Hùng: tạo branch + draft PR sớm để Lâm review interface trước khi merge.
- Setup CI chạy test ngay từ tuần này thay vì tuần sau — mỗi PR fail nhanh hơn local.

#### Kế hoạch tuần tới
- Chung: refactor sensitivity classifier theo chuẩn ISO/IEC 27001/27002/27701/38505-1.
- Lâm: lineage graph + edge metadata (Phase 1 lineage), BuildKit cache mounts.
- Chung: setup multi-language (i18n) cho FE.
- Cả nhóm: thử Claude skills (prd-to-screens / ui-pattern / tcr-apply) cho workflow chung.

---

### Tuần 4 — 23/04 → 29/04/2026 · Lineage + i18n + Claude skills + Readiness V2 schema

**Thành viên hoạt động:** Lâm, Chung, Hùng

#### Đã làm
- **Chung:** Refactor sensitivity classifier theo ISO/IEC 27001 + 27002 + 27701 + 38505-1 — output có reference clause. Setup multi-language (vi/en). Thêm 3 Claude skill: `prd-to-screens`, `ui-pattern`, `tcr-apply`. Viết GUIDELINE.md + PRD.md. Update sensitivity classification.
- **Lâm:** Lineage graph + list components (FE). Lineage edge metadata + API endpoints (BE). Docker BuildKit cache mounts (giảm rebuild từ ~3 phút xuống ~40s). Import page CSV upload + role-based access. Refactor UI components, chart components, dropdown grouping cho user menu.
- **Lâm:** Khởi tạo AI-Readiness V2 — schema + measure registry + seeding script. Implement V2 feature: profile selection + assessment + pillar cards.
- **Hùng:** Refactor metadata service để align core backend. Fix 3 recommended areas từ Phoenix audit.

#### Khó nhất tuần này
- **Quyết định V2 Readiness**: V1 chấm 1 điểm tổng → không trace được. Brainstorm cả buổi sáng giữa "patch V1" vs "V2 mới". Chọn V2 mới song song V1 để không breaking.
- Refactor metadata service (Hùng) phải align core backend mà Lâm build từ Tuần 2 → mất 2 round review để interface khớp.
- Claude skills: lần đầu nhóm viết custom skill, học cách config frontmatter và trigger description.

#### AI tool đã dùng
| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Review schema V2 + measure registry trước khi commit | Phát hiện 2 measure trùng nghĩa (`completeness` vs `coverage`) → gộp lại |
| Claude Code (skill `prd-to-screens`) | Generate FE skeleton cho dataset detail page | Lấy được skeleton + GUIDELINE.md hợp lý |
| ChatGPT | Tra cứu ISO/IEC 27001/27002/27701/38505-1 clause cho sensitivity classifier | Tổng hợp được 18 clause áp dụng được |

#### Học được
- Khi schema cũ ngấm sâu vào audit log + FE → **build mới song song** dễ hơn nhiều so với patch. Trade-off là maintain 2 hệ, chấp nhận được nếu plan clear.
- ISO là **ngôn ngữ chung** với reviewer enterprise. Một label "Restricted (ISO 27001 A.8.2.3)" thuyết phục hơn nhiều so với "Restricted" trần.
- Custom Claude skill rất ích khi nhóm có workflow lặp (vd. PRD → screens → guideline). Tốn 1 buổi viết nhưng dùng lại nhiều lần.

#### Nếu làm lại, sẽ làm khác
- Brainstorm V2 lẽ ra phải có ADR write-up + diagram **trước khi code**, thay vì code rồi viết doc. Lúc viết ISO/IEC 5259 self-assessment ở Tuần 5 mới thấy thiếu.
- Refactor metadata + lineage cùng 1 sprint với nhiều người sửa song song → conflict merge mệt. Tách sprint riêng cho từng module sẽ êm hơn.

#### Kế hoạch tuần tới
- Lâm: implement đầy đủ Readiness V2 UI suite — ScoreRing, LifecycleStepper, VetoBanner, HistorySparkline, ComplianceSummary, DPIA dialog, ML measures.
- Lâm: ISO/IEC 5259 self-assessment doc.
- Chung: Google OAuth + flow SSO.
- Cả nhóm: chuẩn bị demo mid-project.

---

### Tuần 5 — 30/04 → 06/05/2026 · Readiness V2 UI suite + Google OAuth/SSO

**Thành viên hoạt động:** Lâm, Chung

#### Đã làm
- **Lâm — Readiness V2 UI suite (gần như 1 tuần làm mọi component FE):**
  - 5 component foundation: `AssessmentDelta`, `LifecycleStepper`, `MeasureLabel`, `ScoreRing`, `TierBadge`
  - `VetoBanner` + `HistorySparkline` (trực quan hoá xu hướng điểm)
  - `ComplianceSummary` + overall status badge
  - `DPIA dialog` + readiness history
  - ML readiness measures (drift / reproducibility / volume)
  - V2 overview score + framework selection refactor
  - Wire V2 vào production deploy
  - Fix webpack cache bust khi đổi `NEXT_PUBLIC_*`
- **Lâm:** ISO/IEC 5259 self-assessment doc (map V2 measure ↔ ISO clause).
- **Lâm:** Rename "Chấm AI" → "Chấm tự động" cho UX rõ ràng. Localization schema + lineage tab. Responsive cho MeasureLabel + ProfileSelector.
- **Lâm:** Remove `LineageImpactView`, consolidate lineage graph. Report flow documentation + ảnh.
- **Chung:** OAuth Google + flow SSO login. UI login page + manage user. Fix multi-language. Guard admin tự deactivate. Toast Google account deactivated. Update Docker cho Google OAuth.

#### Khó nhất tuần này
- **Webpack cache bust** (df12ea6): rebuild FE mà bundle không thấy env mới — debug ~2 tiếng mới hiểu Next.js inline `NEXT_PUBLIC_*` vào bundle compile-time, nên cache key phải bao gồm hash env.
- **Admin tự deactivate**: admin duy nhất bấm deactivate chính mình → mất quyền luôn. Phải guard ở BE: nếu là admin cuối → 400.
- Đồng bộ render component V2: VetoBanner phải hiện **trên** ScoreRing (cảnh báo trước số), HistorySparkline phải align với LifecycleStepper. 1 ngày để chốt layout.

#### AI tool đã dùng
| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Pair làm 8 component V2: review JSX, generate prop interface, suggest a11y | Tăng tốc ~40%. Phát hiện thiếu `aria-label` ở 3 component |
| Claude Code (skill `tcr-apply`) | Layer T-C-R (Transparency / Control / Recovery) lên ReadinessV2Tab | Sinh được VetoBanner + History view + undo decision |
| ChatGPT | Tra cứu ISO/IEC 5259 clause mapping với measure | Map được 80% measure → clause, 20% còn lại tự decide |
| Cursor | Autocomplete TS types khi viết component | Tiết kiệm ~30% gõ |

#### Học được
- **Veto > Score**: Khi có rủi ro compliance, hiển thị cảnh báo (VetoBanner) **trước** điểm số. User đọc số trước rồi đọc cảnh báo là pattern nguy hiểm.
- Next.js `NEXT_PUBLIC_*` inline vào bundle → mỗi env mới phải bust cache key. Lesson chung: env compile-time = part of cache key.
- Mọi action destructive (deactivate, delete) trên user/role phải check "is this the last admin/owner?".

#### Nếu làm lại, sẽ làm khác
- 8 component V2 commit trong cùng 1 ngày → review khó. Lẽ ra chia 2–3 commit nhỏ (foundation → display → interactive) cho dễ review.
- Setup Google OAuth nên viết e2e test ngay → tuần 6–7 mới phát hiện edge case (viewer redirect, deactivate flow).

#### Kế hoạch tuần tới
- Lâm: Connector Phase 1–5 (live data source + secret store + scheduled crawler), async readiness với Celery, warehouse seed Olist.
- Chung: Viewer flow cho enduser, manage role.
- Hùng: policy rules + LLM auto-evaluate.

---

### Tuần 6 — 07/05 → 13/05/2026 · Connector phases + Celery + Warehouse + Viewer flow + Policy rules

**Thành viên hoạt động:** Lâm, Chung, Hùng

#### Đã làm
- **Lâm — Connector phases (gộp release 07/05, 9 commit liên tiếp):**
  - Phase 1 — register dataset từ live source
  - Phase 4 — secret store + DSN encryption + migration
  - Phase 5 — scheduled crawler + task scheduling + health-check
  - Connection lifecycle, connection edit dialog + last crawl summary
  - `list_tables` + auto-fire scoring khi register
  - Warehouse seeding (Olist) + Docker
- **Lâm:** Async readiness + Celery + job status tracking. Dataset deletion + cascading + UI confirmation. Demo warehouse config + backfill readiness denormalization. Upload help sections. Connection help với step-by-step + security notes.
- **Lâm:** Migration merge policy rules + enrichment heads. Enhance error handling + readiness check trong dialog. Refactor readiness lifecycle states (×2). Remove API keys management. Dashboard pending review metrics. Dataset preview + masking service.
- **Chung:** Sensitivity classification flow. Setup Viewer flow cho enduser. Manage role. Redirect after viewer login. Viewer cần request access để xem metadata. Fix TypeScript errors FE (×2). Review sensitivity. Benchmark.
- **Hùng:** Fix metadata tab + UX. Enable full metadata. Policy rules management + dataset auto-evaluated by LLM.

#### Khó nhất tuần này
- **Connector 5-phase release trong 1 ngày**: Lâm push 9 commit liên tiếp 07/05. Phải plan thứ tự commit kỹ để mỗi commit deploy được, không phá build.
- **Viewer flow + TypeScript**: Thêm role `viewer` làm union type `UserRole` đổi → 5 module switch/case không exhaustive → build fail. Fix mất 2 commit (9321964, 2894b39).
- **Policy rules + migration**: Hùng làm policy rules management, Lâm làm migration merge vào enrichment heads → coordinate kỹ để rule cũ không vỡ.

#### AI tool đã dùng
| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Generate skeleton Connector Phase 1–5 + Celery task | 5 phase hoàn thành trong 1 ngày — không có Claude Code chắc 3–4 ngày |
| Claude Code | Pair debug TypeScript union type khi thêm role Viewer | Suggest dùng `assertNever` exhaustiveness check cho lần sau |
| Claude Code | Review migration policy rules trước apply | Bắt được 1 case mất index sau migration |
| ChatGPT | Generate fake Olist data SQL cho warehouse seed | 5 bảng sample với foreign key đầy đủ |

#### Học được
- Khi thêm role mới vào union type → dùng `assertNever` để compile-time bắt mọi switch/case còn thiếu.
- Async-by-default cho LLM endpoint là đáng vì tránh FE timeout. Celery + Redis là overhead chấp nhận được.
- Secret store phải có ngay từ Phase 1 chứ không phải "sau khi có vài connection rồi thêm". Migration plain → encrypted phức tạp hơn.
- Pending review metrics ở dashboard giúp steward biết việc cần làm — không cần đi tìm trong từng dataset.

#### Nếu làm lại, sẽ làm khác
- Phase 1–5 Connector lẽ ra chia 2 ngày + 2 PR (Phase 1+4 = đăng ký + secret store; Phase 5 + Celery = scheduled + async) → review dễ hơn.
- Policy rules + migration cùng tuần → nên có integration test riêng cho migration trước khi apply.
- Thêm role Viewer mà không update đồng thời mọi switch/role check → fail lan diện rộng. Lần sau: 1 PR riêng cho schema role, 1 PR riêng cho flow.

#### Kế hoạch tuần tới
- Chung: tracking usage token + price (LLM cost monitoring).
- Lâm: bộ HITL — reject path + pending review queue + AI evidence inline + AI recommendation advisor (advisory only).
- Lâm: fix CSV UTF-8 BOM, stateless `suggest-metadata` + CSV templates + AI generate button.
- Lâm: refactor connect/import UI theo style Linear/Stripe (minimal trim).

---

### Tuần 7 — 14/05 → 16/05/2026 · Token tracking + HITL + AI advisor + UI trim _(đang chạy)_

**Thành viên hoạt động:** Chung, Lâm

#### Đã làm
- **Chung (14/05):** Tracking usage token + price — record từng LLM call (prompt tokens + completion tokens + USD).
- **Lâm (16/05 — release batch HITL + AI advisor):**
  - Fix CSV emit UTF-8 BOM (Excel mở tiếng Việt đúng).
  - Sensitivity review: surface AI evidence + confidence inline (không phải mở popup mới đọc được).
  - Stateless `suggest-metadata` endpoint (không persist, dùng cho demo + preview).
  - AI generate button + CSV sample templates ở connect/import.
  - HITL: reject path trong dialog + pending review queue page.
  - **AI recommendation advisor (advisory only)** — gợi ý approve/reject access request có reason + confidence, **không tự duyệt**.
  - Refactor connect/import — aggressive minimal trim theo style Linear/Stripe.
  - Drop sensitivity review queue UI (dùng thử rồi đổi approach) + prune i18n keys.

#### Khó nhất tuần này
- **Quyết định AI advisor advisory-only vs auto-approve**: brainstorm khá lâu. Cuối cùng chọn advisory-only vì rủi ro leak PII nếu LLM nhầm. Steward bấm nút cuối.
- **Drop UI sau khi đã build**: sensitivity review queue UI làm xong, sau đó nhận ra approach khác phù hợp hơn → drop hẳn UI + dọn i18n keys. Khó về tâm lý (đã làm rồi tiếc) nhưng đúng technical.
- **CSV BOM**: Excel mở CSV tiếng Việt bị mojibake. Fix nhỏ nhưng phải đảm bảo BOM không phá download cho user Linux/Mac.

#### AI tool đã dùng
| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Generate HITL reject flow + pending review queue page | 1 buổi xong cả flow BE + FE |
| Claude Code | Review refactor connect/import theo style Linear/Stripe | Gợi ý drop 4 component không cần thiết, prune ~15 i18n key |
| Claude Code | Pair design AI recommendation advisor — phân tách "AI suggest" vs "human decide" | Đảm bảo advisor không có quyền approve trực tiếp ở API layer |
| Claude API + OpenAI API | So sánh price model 2 provider cho tracking usage | Schema generic được cho cả 2 provider |

#### Học được
- **Advisory-only is the default** cho mọi AI recommendation ảnh hưởng access/permission. Auto-approve chỉ chấp nhận cho trường hợp non-destructive + reversible.
- Đôi khi quyết định technical đúng là **xoá UI mình vừa build**. Sunk-cost không phải lý do để giữ.
- Hiển thị AI evidence + confidence **inline** thay vì popup → user không skip phần đọc lý do.
- Refactor "aggressive minimal trim" theo style mature product (Linear/Stripe) làm UI dễ hơn, nhưng cần dám xoá nhiều.

#### Nếu làm lại, sẽ làm khác
- AI advisor nên thiết kế advisory-only từ đầu thay vì build hướng "AI auto-decide" rồi quay đầu. Mất 1 ngày tinkering.
- Sensitivity review queue lẽ ra POC trên Figma trước khi build code thật → đỡ phải drop.

#### Kế hoạch tuần tới (Sprint 8 — sau 16/05)
- Hoàn thiện token + price dashboard cho admin (Chung).
- Tăng coverage HITL: reject path → đầy đủ notification + audit (Lâm).
- Tiếp tục refactor UI minimal theo style Linear/Stripe cho dataset detail page (Lâm).
- Thu thập feedback demo, plan Sprint 8 với Hùng.
