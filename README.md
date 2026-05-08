# Starter Code App

A template for building AI Agents in Python.

## Structure

```
├── src/
│   ├── agent.py        # Main agent loop
│   ├── tools.py        # Tool definitions
│   └── config.py       # Configuration
├── scripts/
│   ├── setup_hooks.sh  # One-time hook installer
│   ├── log_hook.py     # AI tool hook handler
│   └── submit_log.py   # Submits logs on git push
├── requirements.txt
├── .env.example
├── AGENTS.md           # Rules for using AI coding agents
├── JOURNAL.md          # Weekly journal — product journey & learnings
└── WORKLOG.md          # Technical decisions, task assignments, brainstorming
```

## Getting Started

### 1. Clone and setup

```bash
git clone <repo-url>
cd <repo>

# Install git pre-push hook (required, run once)
bash scripts/setup_hooks.sh
```

### 2. Configure environment

```bash
cp .env.example .env
```

Open `.env` and fill in your `ANTHROPIC_API_KEY`. The `AI_LOG_*` variables are pre-filled.

### 3. Run

```bash
python -m venv venv
source venv/bin/activate       # Linux/Mac
# or: venv\Scripts\activate    # Windows

pip install -r requirements.txt
python -m src.agent
```

## Demo Warehouse (AI20K-153 catalog)

The catalog ships with a separate Postgres "warehouse" container holding
50k+ rows of synthetic e-commerce data (Phase 6 connector showcase). After
deploy, the catalog auto-registers 9 datasets pointing at it.

### DSN to use the warehouse from the catalog

```
postgresql+psycopg://wh_reader:<WH_READER_PASSWORD>@warehouse:5432/warehouse
```

- **Hostname** is the Docker service name `warehouse` — not `localhost`.
  Backend resolves it via Docker DNS.
- **From the host machine** (e.g. `psql` on your laptop): use `localhost:5434`
  instead. Port mapping only works in dev profile (`docker-compose --profile=warehouse up`).
- **Default `WH_READER_PASSWORD`**: `demo_pw`. Override via `.env.production`.

### Available tables (schema `ecom`)

`customers`, `orders`, `order_items`, `payments`, `reviews`, `products`,
`product_categories`, `sellers`, `geolocation` — see
[docs/DEPLOYMENT.md](./docs/DEPLOYMENT.md#demo-warehouse--kết-nối-dsn) for
row counts and primary keys.

### Use it in the UI

`/connect` wizard → paste the DSN above + table name like `ecom.customers`
→ Test → Register. Schema is auto-discovered, readiness + sensitivity
score automatically.

## Weekly Journal

Update **[JOURNAL.md](./JOURNAL.md)** at the end of every week to document your product-building journey:

- Features shipped
- AI tools used and how they helped
- Hardest problem of the week and how you solved it
- What you'd do differently
- Plan for next week

> JOURNAL.md **must be updated** before each PR. It is your learning record for the course.

## Worklog

Update **[WORKLOG.md](./WORKLOG.md)** whenever your team makes a technical decision or changes direction:

- **Technical decisions** — why did you choose this approach over alternatives?
- **Task assignments** — who does what, by when
- **Brainstorming** — options considered, pros/cons, conclusion
- **Important bugs** — root cause and fix

See each file for the format and examples.

## AI Logging

Prompts and tool calls are **automatically logged** when you use any supported AI tool (Claude Code, Cursor, Codex, Gemini, Copilot). No manual steps needed after running `setup_hooks.sh`.

See [AGENTS.md](./AGENTS.md) for details.

## Metadata Generation Service

Project now includes a metadata generation service aligned with:

- ISO/IEC 11179 (Metadata Registries)
- ISO 15836 (Dublin Core)
- DCAT-3 (Data Catalog Vocabulary)

Main module:

- `src/metadata_service.py`

Demo script:

```bash
python scripts/demo_metadata_generation.py
```

The service supports:

- Multi-source ingestion (API payload, JSON, CSV text)
- Automatic schema/data element extraction
- Heuristic completion for missing metadata
- Optional LLM enrichment for richer descriptions and semantic tags
- DCAT dataset/distribution export for data catalog integration

### Mixing 3 Standards Effectively

The implementation follows a layered model for AI-ready catalogs:

- Structure: DCAT-3 model (`dcat` block in output)
- Vocabulary: Dublin Core Terms (`dct:*` properties inside DCAT)
- Governance: ISO/IEC 11179 metadata registry (`metadata_registry` block)

How this is implemented:

- Every dataset field becomes an ISO/IEC 11179 element (`iso_11179_elements`)
- Elements are registered into a registry projection (`metadata_registry`)
- DCAT output embeds registry links through `mdr:dataElementBindings`

Redundancy control (thin payload):

- `metadata_registry.canonical_registry_items` stores canonical element definitions
- `metadata_registry.data_element_bindings` stores only `{column_name, registry_item_id}`
- `dcat.mdr:dataElementBindings` also stores only lightweight bindings

This ensures columns with equivalent business meaning (for example `user_id` variants)
can be canonically mapped and governed across multiple datasets.
