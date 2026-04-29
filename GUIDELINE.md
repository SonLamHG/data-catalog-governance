# GUIDELINE — AI Data Catalog & Governance Platform (AI20K-153)

> Tech stack: see `PRD §Tech stack`. All existing screens use Next.js 15 + shadcn/ui + TanStack Query.

---

## UI patterns in use

This is a multi-surface enterprise platform. Three patterns run in parallel:

| Pattern | Where used |
|---------|-----------|
| **3. Query → structured result** | `/catalog` — NL/keyword search → filtered dataset table |
| **1. Chat + context panel** | `/ask` (new) — NL question → answer + cited dataset cards |
| **6. Queue + approval** | `/review` (new) — batch AI classifications → human approves/rejects |

The shell is a classic fixed-sidebar admin layout. The AI sits inside the catalog, not on top of it.

---

## App shell

```
┌─── Sidebar (w-56, fixed) ──┬─── Main content (flex-1, scrollable) ───┐
│  [Logo + wordmark]         │  <page-specific layout>                 │
│                            │                                          │
│  EXPLORE                   │                                          │
│    Dashboard               │                                          │
│    Catalog                 │                                          │
│    Ask AI          ← NEW   │                                          │
│                            │                                          │
│  GOVERNANCE                │                                          │
│    Review Queue    ← NEW   │                                          │
│    Violations              │                                          │
│    Import                  │                                          │
│                            │                                          │
│  ADMIN (admin only) ← NEW  │                                          │
│    Users                   │                                          │
│                            │                                          │
│  ──────────────────        │                                          │
│  [UserMenu + ThemeToggle]  │                                          │
│  [v0.1 · AI20K-153]        │                                          │
└────────────────────────────┴──────────────────────────────────────────┘
```

**Sidebar rules:**
- Import and Review Queue: hidden for `viewer` role
- Admin section: shown only for `admin` role
- Active route: left border indicator + accent background (already implemented)

---

## Screen: /dashboard — Governance Overview

**Layout: 4-zone stacked grid, max-w-7xl**

```
┌─────────────────────────────────────────────────────────────┐
│  [H1: Governance Dashboard]  [subtitle]                     │
├──────────────┬──────────────┬──────────────┬────────────────┤
│  Total       │  Avg         │  Missing     │  Violations    │
│  Datasets    │  Readiness   │  Desc/Owner  │  (red if > 0)  │
│  (KPI card)  │  (KPI card)  │  (KPI card)  │  (KPI card)    │
├──────────────┴──────────────┼──────────────┴────────────────┤
│  Sensitivity distribution   │  Readiness level distribution  │
│  (bar chart, 4 bars)        │  (bar chart, 5 bars in order)  │
├─────────────────────────────┼──────────┬────────────────────┤
│  Source breakdown           │  Pending │  Recent violations  │
│  (progress bars per system) │  review  │  (3 items preview)  │
│                             │  (count) │                      │
├─────────────────────────────┴──────────┴────────────────────┤
│  ← ADD: "Needs Attention" table                             │
│  Columns: dataset | sensitivity | readiness_score | status  │
│  Rows: top 5 lowest readiness OR pending review             │
│  Each row links to /catalog/[id]                            │
└─────────────────────────────────────────────────────────────┘
```

**Component details:**
- **KPI cards:** icon (top-right) + big number + subtext. Tone: `danger` (red) for violations > 0, `warn` (amber) for missing descriptions > 0, default (primary) otherwise.
- **Sensitivity chart:** bar chart with 4 bars colored by sensitivity level (green=public, blue=internal, amber=confidential, red=restricted). Tooltip shows label + count.
- **Readiness chart:** bar chart with 5 bars in pyramid order (findable→safe), colored by tier (gray→green progression). Shows how datasets are distributed across maturity levels.
- **Source breakdown:** horizontal progress bar per source system, sorted by count descending.
- **Needs Attention table (ADD):** query `GET /datasets?page_size=5` sorted by readiness_score ASC or filter pending review. Show readiness bar inline. No actions on this table — it's a "jump to" surface.

**What NOT to add:** quick-action buttons, real-time refresh, animated counters.

---

## Screen: /catalog — Catalog List

**Layout: sidebar filter (w-60) + main area (flex-1), full viewport height**

```
┌─ Filter sidebar ──────┬─ Main area ──────────────────────────────┐
│  [Filters]            │  [H1: Data Catalog]  [count subtitle]    │
│                       │                                           │
│  SOURCE SYSTEM        │  [Search input + Submit]  [density]  [X] │
│  □ OMS  (5)          │  [← ADD: Import CSV button (right)]      │
│  □ CRM  (4)          │                                           │
│  □ ...               │  [Active filter chips row]                │
│                       │                                           │
│  SENSITIVITY          │  ┌─────────────────────────────────────┐ │
│  □ Public   (2)      │  │ Name │ Source │ Owner │ Sensitivity  │ │
│  □ Internal (8)      │  │      │        │       │ Readiness    │ │
│  □ ...               │  │      │        │       │ Tags         │ │
│                       │  │ ...  │  ...   │  ...  │ ...          │ │
│  READINESS LEVEL      │  └─────────────────────────────────────┘ │
│  □ Findable  (3)     │                                           │
│  □ ...               │  [Pagination: prev | page N of M | next] │
│                       │                                           │
│  TAGS                 │                                           │
│  □ orders            │                                           │
│  □ ...               │                                           │
└───────────────────────┴───────────────────────────────────────────┘
```

**Component details:**
- **Search:** submit on Enter or button click. Active search shows as a chip above the table. Clearing resets to full list.
- **"Import CSV" button (ADD):** shown only for `admin` and `data_steward` roles. Positioned right of the search row. Links to `/import`.
- **Table rows:** clicking dataset name navigates to `/catalog/[id]`. Business description shown as muted subtext in the name cell. Readiness bar shows color-coded score; on hover, tooltip shows exact score + level label.
- **Density toggle:** comfortable (py-3 rows) / compact (py-1.5 rows). State stored in component (not persisted).
- **Empty state:** different message for "no datasets at all" vs. "no results for current filters."

**Improvements (Tag as TODO):**
- Semantic search toggle — only add when backend `/search?mode=semantic` endpoint exists.

---

## Screen: /catalog/[id] — Dataset Detail

**Layout: scrollable page, max-w-7xl, top header + tabs**

```
┌────────────────────────────────────────────────────────────────┐
│  [← Catalog]                                                   │
│                                                                │
│  [Dataset name]  [source badge]  [sensitivity badge]          │
│  [business_description — up to 3 lines]                       │
│  [Owner: X]  [Updated: date]  [Scanned: date]                 │
│  [tag chips]                                                   │
│                                          [Edit] [Enrich ←ADD] │
│                                          [Classify ←ADD] [Reassess] │
│                                                                │
│  [Tabs: Overview | Schema (N) | Readiness | Sensitivity | Lineage (N)] │
├────────────────────────────────────────────────────────────────┤
│  [Tab content — see below]                                     │
└────────────────────────────────────────────────────────────────┘
```

### Action buttons (top-right, visible to admin + data_steward)

| Button | Icon | API call | Behavior |
|--------|------|----------|----------|
| Edit | Pencil | PATCH /datasets/{id} | Opens edit dialog (already exists) |
| Enrich (ADD) | Wand2 | POST /ai/enrich/{id} | Shows loading spinner, toasts result, refetches |
| Classify (ADD) | Tag | POST /ai/classify/{id} | Same pattern as Enrich |
| Reassess | Sparkles | POST /ai/assess-readiness/{id} | Already implemented |

All 3 AI buttons: disabled while any is loading, show Loader2 spinner inline, toast.success/error on completion.

### Tab: Overview

```
┌──────────────────┬──────────────────┬──────────────────┐
│  AI-Readiness    │  Sensitivity     │  Schema          │
│  Score: XX.X     │  [badge]         │  N columns       │
│  Level: [label]  │  XX% confidence  │                  │
│                  │  [review status] │                  │
└──────────────────┴──────────────────┴──────────────────┘

← ADD: 5-tier readiness stepper
┌──────────────────────────────────────────────────────────┐
│  Findable ──● Understandable ──○ Accessible ──○ ...     │
│  (filled dot = achieved, empty = not yet)               │
│  Current level label below current dot                  │
└──────────────────────────────────────────────────────────┘
```

Stepper implementation: a horizontal flex row with 5 nodes. Each node is a circle (filled=achieved, outlined=not yet) connected by a line. Current level has a primary color fill. Clicking a node scrolls to Readiness tab.

### Tab: Schema

Table with columns: `column_name` (monospace) | `data_type` | `nullable` (yes/no badge) | `description` | `sample_hint` (muted).

Rows: one per column. No actions. Sticky header.

### Tab: Readiness

```
┌─ Dimension scores ─────────────────┬─ Blocking gaps ────────────────┐
│  Findable       [bar] XX           │  • Gap 1 (red bullet)           │
│  Understandable [bar] XX           │  • Gap 2                        │
│  Accessible     [bar] XX           │                                  │
│  Trustworthy    [bar] XX           ├─ Recommended actions ───────────┤
│  Safe           [bar] XX           │  → Action 1 (green arrow)       │
│  [model_version badge]             │  → Action 2                     │
└────────────────────────────────────┴─────────────────────────────────┘
[Assessed: date · Review status · [Review button] (data_steward+ only)]
```

### Tab: Sensitivity

```
[Sensitivity badge]  [XX% confidence]  [model_version badge]  [review badge]

EXPLANATION
  [paragraph text]

EVIDENCE
  • evidence item 1
  • evidence item 2

← ADD: ISO COMPLIANCE
  Personal data category: [badge: none | personal_data | sensitive_personal_data]
  Applicable regulations: [GDPR] [PDPA] [HIPAA] [PCI-DSS]  (badge per regulation)
  ISO controls: [ISO/IEC 27001:2022 A.5.12] [...]  (monospace badge per control)
  Handling instructions: [paragraph text from API]

[Classified: date · [Review button] (data_steward+ only)]
```

ISO compliance display: pull from `ds.sensitivity.personal_data_category`, `ds.sensitivity.applicable_regulations`, `ds.sensitivity.iso_controls`, `ds.sensitivity.handling_instructions`. These fields are already in the `SensitivityResult` API schema. Show this section only when the fields are non-null.

### Tab: Lineage

```
[Incoming: N edges · Outgoing: N edges]     [Graph | Impact | List]

[View content: LineageGraph / LineageImpactView / LineageList]
(already implemented — keep as-is)
```

---

## Screen: /violations — Policy Violations

**Layout: narrow page, max-w-6xl, header + filter pills + card list**

```
[H1: Policy Violations]  [subtitle]

[Severity pills: All | Critical | High | Medium | Low]
← ADD: [Status pills: All statuses | Open | Resolved | Dismissed]

[Card list]
  ┌─────────────────────────────────────────────────────────┐
  │  [severity badge]  [dataset_name link]  [type badge]    │
  │  [status badge]                                          │
  │  [violation message]                                    │
  │  [date]                   [Resolve] [Dismiss]  ← ADD    │
  └─────────────────────────────────────────────────────────┘

[Pagination — add when > 20 items]
```

**Improvements:**
- Status filter: new pill row below severity pills. Filters `open` / `resolved` / `dismissed`.
- Resolve / Dismiss buttons: shown only for `admin` and `data_steward`. Call `PATCH /violations/{id}` if endpoint exists; otherwise surface as "coming soon" disabled buttons.
- Pagination: `GET /violations?page=1&page_size=20`. Already in API contract.

---

## Screen: /import — CSV Import

**Layout: single column, max-w-3xl**

```
[H1: Import Datasets]  [subtitle]

┌─ Upload card ────────────────────────────────────────────┐
│  datasets.csv dropzone                                    │
│  [Dropzone: drag/drop or click]                          │
│  Headers: dataset_name, source_system, description, ...  │
│  ← ADD: [Download sample →]  (links to docs/sample_datasets.csv) │
│                                                           │
│  columns.csv dropzone                                     │
│  [Dropzone: drag/drop or click]                          │
│  Headers: dataset_name, column_name, data_type, ...      │
│  ← ADD: [Download sample →]  (links to docs/sample_columns.csv) │
│                                                           │
│  ← ADD: [☐ Auto-run AI enrichment after import]          │
│                                                           │
│  [Import] [Reset]                                         │
└───────────────────────────────────────────────────────────┘

[Result card — shown after submit]
  Status: processing → completed / failed
  ← IMPROVE: poll GET /imports/{id} every 2s while status = processing
  Rows processed / total | Error count
  [Error list if any]
  [View in catalog] [Import another]
```

**Polling behavior:**
- On successful submit, save `job.id` from response.
- While `job.status === "processing"` or `"pending"`: poll `GET /api/v1/imports/{id}` every 2 seconds using `setInterval`. Clear interval on `completed`/`failed`.
- Show animated progress bar (indeterminate) while polling.
- Show final row count and errors when done.

**Sample links:** serve the CSV files at `/docs/sample_datasets.csv` and `/docs/sample_columns.csv` (static files in Next.js `/public` or direct link to repo `/docs/`).

---

## Screen: /ask — AI Q&A (NEW, Pattern 1)

**Layout: two-column, full viewport height, no scroll on outer container**

```
┌─── Conversation panel (flex-1) ──────────┬─── Evidence panel (w-80) ──────────┐
│                                          │                                      │
│  [Suggested questions — chips, top]      │  CITED DATASETS                      │
│  "Which datasets have PII?"             │  ┌──────────────────────────────┐   │
│  "Safe for churn prediction?"           │  │  [dataset_name]              │   │
│  "Who owns CRM data?"                   │  │  [sensitivity badge]         │   │
│                                          │  │  Readiness: [score bar]     │   │
│  ─────────────────────────────────────  │  │  [→ View in catalog]         │   │
│                                          │  └──────────────────────────────┘   │
│  [Message history, scrollable]          │  (one card per cited dataset)        │
│    User: "..."                          │                                      │
│    AI: "..." [● confidence dot]         │  ─────────────────────────────────  │
│                                          │                                      │
│  ─────────────────────────────────────  │  HOW THIS WORKS                      │
│  [Input textarea]  [Send]              │  "Câu trả lời được tổng hợp từ      │
│  [■ Stop — visible while streaming]    │   metadata thực tế trong catalog.    │
│                                          │   AI không bịa thông tin."          │
└──────────────────────────────────────────┴──────────────────────────────────────┘
```

**Component details:**
- **Suggested questions:** 3–4 fixed chips at top of conversation. Clicking fills the input. Hidden once user has typed 1 message.
- **Message history:** assistant messages stream token-by-token. Each assistant message has a confidence dot (green ≥0.8, yellow ≥0.5, red <0.5).
- **Evidence panel:** updates as each assistant message arrives. Shows 1–3 dataset cards referenced in the answer. Each card: name, sensitivity badge, readiness score bar, link to `/catalog/[id]`. If no datasets cited, shows "Không tìm thấy dataset liên quan."
- **Stop button:** shown while streaming. Calls `AbortController.abort()` on the fetch.
- **Input:** textarea, auto-resize, Shift+Enter for newline, Enter to submit. Disabled while streaming.

**Backend requirement:** needs a chat endpoint, e.g., `POST /api/v1/ask` that accepts `{ question: string }` and returns a streaming response with `{ answer: string, cited_datasets: DatasetSummary[], confidence: float }`. If not yet built, this screen should show a "coming soon" placeholder.

### T·C·R checklist for /ask

**T — Transparency**
- [ ] Evidence panel shows only real dataset cards fetched from catalog (no hallucinated dataset names)
- [ ] Streaming status line shows "Đang tìm trong catalog..." while processing
- [ ] Confidence dot (green/yellow/red) visible on each assistant message

**C — Control**
- [ ] Stop button aborts streaming mid-response (AbortController)
- [ ] Cmd+K (or button) clears chat history and resets evidence panel
- [ ] Edit-last-message: user can click pencil icon on last message to re-send with edits

**R — Recovery**
- [ ] Error bubble with "Thử lại" button when fetch fails
- [ ] Thumbs-down icon on each assistant message to flag bad answers
- [ ] "Không tìm thấy dataset nào phù hợp" graceful empty state (NOT "I don't know")

---

## Screen: /review — Review Queue (NEW, Pattern 6)

**Layout: header counts + filter row + table, max-w-7xl**

```
[H1: Review Queue]

┌─── Counts row ──────────────────────────────────────────────┐
│  [Sensitivity pending: N]  [Readiness pending: N]  [All: N] │
└─────────────────────────────────────────────────────────────┘

[Filter: Type: All | Sensitivity | Readiness]
[Confidence: ≤ 0.5 (low) | ≤ 0.7 (medium) | All]

┌─────────────────────────────────────────────────────────────┐
│  □  Dataset    Type         AI result   Confidence  Age   Actions  │
│  □  [name]    sensitivity  confidential  ●82%      2d    [✓][✗]   │
│  □  [name]    readiness    findable      ●61%      5d    [✓][✗]   │
│  ...                                                        │
└─────────────────────────────────────────────────────────────┘

[Bulk action bar — shown when ≥1 selected]
  [Approve N selected]  [Clear selection]

[Undo toast: "Approved 3 items · Undo" — 10s window]
```

**Component details:**
- **Counts row:** fetch from `GET /dashboard` (`datasets_pending_review`) split by type via `GET /datasets?readiness=not_assessed` vs `GET /datasets?sensitivity_review=pending`. Or dedicate a backend endpoint.
- **Table rows:** each row is a pending review item. Clicking dataset name opens `/catalog/[id]` in a new tab.
- **Confidence dot:** green ≥0.8, yellow ≥0.5, red <0.5. Show as colored dot + percentage.
- **Age:** how many days since `classified_at` / `assessed_at`. "2d ago" format.
- **Actions per row:** Approve (✓ green) and Reject (✗ red). Approve calls `POST /datasets/{id}/sensitivity/review` or `POST /datasets/{id}/readiness/review` with `{ review_status: "approved" }`. Reject opens an inline textarea for comment.
- **Keyboard shortcuts:** When row is focused, `A` = approve, `R` = reject, `J/K` = move to next/previous row.
- **Bulk approve:** checkbox selects rows; "Approve N" sends N requests in parallel.
- **Undo:** after approve/reject, show sonner toast with undo option (re-call with opposite status) for 10 seconds.

### T·C·R checklist for /review

**T — Transparency**
- [ ] Confidence dot visible on every row (green/yellow/red + %)
- [ ] 1-line AI reasoning shown on row expand (collapsible explanation from `sensitivity.explanation` / `readiness.current_level`)
- [ ] Header counts always current (refetch after each review action)

**C — Control**
- [ ] Bulk select + shift-click range selection
- [ ] Keyboard shortcuts: J/K (navigate), A (approve), R (reject)
- [ ] Filter by confidence threshold to prioritize low-confidence items first

**R — Recovery**
- [ ] Undo toast (10s) for last action, supports undoing bulk actions
- [ ] "Flag for re-review" option instead of plain reject (sets a flag, doesn't mark as rejected)
- [ ] Error state per row if API call fails (inline red message, retry button)

---

## Screen: /admin/users — User Management (NEW, admin only)

**Layout: simple page, max-w-4xl**

```
[H1: User Management]

                                     [Invite user button →]

┌──────────────────────────────────────────────────────────┐
│  Email             Name          Roles        Active  Actions │
│  user@co.com       Alice Wang    data_steward   ✓      [Edit] │
│  admin@co.com      Bob Smith     admin          ✓      [Edit] │
│  view@co.com       Carol Lin     viewer         ✓      [Edit] [Deactivate] │
└──────────────────────────────────────────────────────────┘
```

**Component details:**
- Role badges inline. Multi-role users show multiple badges.
- Edit: opens a dialog with role checkboxes (admin, data_steward, viewer). Calls `PATCH /users/{id}` (if endpoint exists).
- Deactivate: confirmation dialog → calls `PATCH /users/{id} { is_active: false }`.
- Show this page only when backend supports user management CRUD. Otherwise, surface as "coming soon."

---

## Hinge rule

All LLM calls go through `backend/app/ai/clients/openai_client.py`. Frontend never calls OpenAI directly. Swap model = edit one file.

---

## What NOT to build yet

- Semantic search toggle (`/catalog` search bar) — only add when backend supports `?mode=semantic`
- AI-assisted lineage suggestion — needs richer metadata first
- Duplicate / overlap detection — phase 3
- Steward copilot (proactive AI suggestions) — phase 3
- Policy remediation suggestions — phase 3
- Graph database — not needed for current data model
- Mobile layout / responsive polish
- Dark mode (already have ThemeToggle but don't over-invest in polish)
- i18n beyond current EN/VI support
- Fine-tuning models
- Multi-tenant architecture

---

## Build order recommendation

1. **`/review` queue** — highest value for data_stewards, reuses existing review dialogs
2. **Enrich + Classify buttons on `/catalog/[id]`** — completes the AI action set
3. **ISO compliance display in sensitivity tab** — API data is already there, just needs UI
4. **`/ask` AI Q&A** — requires backend `/ask` endpoint first; build UI skeleton while BE is in progress
5. **Dashboard "Needs Attention" table** — quick win, just a filtered dataset query
6. **Import polling** — async UX improvement
7. **Violations actions (Resolve/Dismiss)** — requires BE PATCH endpoint
8. **`/admin/users`** — requires BE user CRUD endpoints
