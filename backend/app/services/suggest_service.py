"""Stateless metadata-suggestion service.

Used by the connector wizard (frontend) to prefill `dataset_name`,
`description`, `business_description`, `tags`, `owner_team` BEFORE the
dataset is registered. No DB writes — caller decides whether to keep or
discard the suggestion.

If `OPENAI_API_KEY` is configured, calls the LLM with the freshly
discovered schema. Otherwise falls back to a deterministic heuristic so
the button always returns something useful.
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any

from app.ai.clients.openai_client import call_structured
from app.core.config import settings
from app.models.dataset import DatasetTag

log = logging.getLogger(__name__)

SUGGEST_MODEL = "gpt-4o-mini"
SUGGEST_PROMPT_VERSION = "suggest-v1"


SUGGEST_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "dataset_name": {
            "type": "string",
            "description": "snake_case English name, succinct, reflects content",
        },
        "description": {
            "type": "string",
            "description": "Mo ta ky thuat 1 cau, tieng Viet",
        },
        "business_description": {
            "type": "string",
            "description": "Mo ta business 2-3 cau, tieng Viet",
        },
        "tags": {
            "type": "array",
            "items": {"type": "string"},
            "description": "3-5 tags, English, lowercase, kebab-case",
        },
        "suggested_owner_team": {
            "type": "string",
            "description": "Team name, lowercase, kebab-case",
        },
    },
    "required": [
        "dataset_name",
        "description",
        "business_description",
        "tags",
        "suggested_owner_team",
    ],
    "additionalProperties": False,
}


def _load_system_prompt() -> str:
    prompt_file = Path(__file__).parent.parent / "prompts" / "suggest" / "system_v1.txt"
    return prompt_file.read_text(encoding="utf-8")


def _slug_name(text: str) -> str:
    """Lowercase + snake_case sanitiser for dataset_name fallback."""
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return clean or "dataset"


def _kebab(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return clean or "data"


def _build_user_prompt(
    *,
    source_table: str,
    source_system: str | None,
    columns: list[dict[str, Any]],
    sample_rows: list[dict[str, Any]] | None,
    existing_tags: list[str],
) -> str:
    parts: list[str] = [
        "Phan tich source table sau va de xuat metadata cho dataset:",
        "",
        f"**Source table**: {source_table}",
    ]
    if source_system:
        parts.append(f"**Source system**: {source_system}")
    parts.append("")
    parts.append("**Schema (cot va kieu du lieu)**:")
    parts.append(json.dumps(columns, ensure_ascii=False))
    if sample_rows:
        parts.append("")
        parts.append("**Sample rows (≤10)**:")
        parts.append(json.dumps(sample_rows[:10], ensure_ascii=False, default=str))
    if existing_tags:
        parts.append("")
        parts.append(
            "**Existing tags trong catalog** (uu tien tai su dung neu sat nghia, dung bia tag moi khi co tag phu hop):"
        )
        parts.append(", ".join(sorted(existing_tags)[:50]))
    parts.append("")
    parts.append("Tra ve ket qua theo dung JSON schema da dinh nghia.")
    return "\n".join(parts)


def _fallback_suggestion(
    *,
    source_table: str,
    source_system: str | None,
    columns: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deterministic heuristic when LLM is unavailable.

    Same shape as the LLM output so callers don't need to branch.
    """
    base_name = source_table.split(".")[-1] if "." in source_table else source_table
    dataset_name = _slug_name(base_name) or "dataset"

    description_parts = [f"Dataset {dataset_name}"]
    if source_system:
        description_parts.append(f"thu thap tu he thong {source_system}")
    description_parts.append(f"voi {len(columns)} cot")
    description = ", ".join(description_parts) + "."

    business_description = (
        f"Dataset {dataset_name} luu tru du lieu nghiep vu tu nguon {source_system or 'he thong'}. "
        "Dung de phan tich va van hanh hang ngay."
    )

    token_pool: list[str] = []
    token_pool.extend(re.findall(r"[a-zA-Z0-9]{3,}", dataset_name.lower()))
    if source_system:
        token_pool.extend(re.findall(r"[a-zA-Z0-9]{3,}", source_system.lower()))
    for col in columns:
        name = col.get("name") or ""
        token_pool.extend(re.findall(r"[a-zA-Z0-9]{3,}", name.lower()))

    stop = {
        "dataset", "data", "table", "the", "and", "for", "with", "from",
        "this", "that", "was", "were", "are", "int", "str", "text", "varchar",
    }
    tags_seen: list[str] = []
    for tok in token_pool:
        if tok in stop or len(tok) < 3:
            continue
        kebab = _kebab(tok)
        if kebab and kebab not in tags_seen:
            tags_seen.append(kebab)
        if len(tags_seen) >= 5:
            break
    tags = tags_seen or ["data"]

    return {
        "dataset_name": dataset_name,
        "description": description,
        "business_description": business_description,
        "tags": tags,
        "suggested_owner_team": "data-engineering",
        "source": "fallback",
    }


def _load_existing_tags(db: Any) -> list[str]:
    """Pull the existing tag vocabulary so the LLM can reuse instead of inventing.

    Cheap query — DatasetTag is indexed; we cap to 200 in case the catalog
    is large, which is plenty for the prompt budget.
    """
    if db is None:
        return []
    try:
        rows = (
            db.query(DatasetTag.tag)
            .distinct()
            .limit(200)
            .all()
        )
        return [r[0] for r in rows if r[0]]
    except Exception:
        # If schema isn't fully migrated in some env, don't fail the whole
        # request — just lose the reuse hint.
        return []


def suggest_metadata(
    *,
    source_table: str,
    source_system: str | None,
    columns: list[dict[str, Any]],
    sample_rows: list[dict[str, Any]] | None = None,
    db: Any = None,
) -> dict[str, Any]:
    """Return a metadata suggestion for a not-yet-registered source.

    Always returns the same shape; `source` field is "llm" or "fallback".
    """
    if not settings.OPENAI_API_KEY:
        return _fallback_suggestion(
            source_table=source_table,
            source_system=source_system,
            columns=columns,
        )

    existing_tags = _load_existing_tags(db)

    try:
        t0 = time.perf_counter()
        result, usage = call_structured(
            system_prompt=_load_system_prompt(),
            user_prompt=_build_user_prompt(
                source_table=source_table,
                source_system=source_system,
                columns=columns,
                sample_rows=sample_rows,
                existing_tags=existing_tags,
            ),
            json_schema=SUGGEST_JSON_SCHEMA,
            schema_name="suggest_metadata",
            model=SUGGEST_MODEL,
            temperature=0.2,
            include_usage=True,
        )
        duration_ms = (time.perf_counter() - t0) * 1000

        if db is not None:
            try:
                from app.repositories.ai_usage_repo import create_log

                create_log(
                    db,
                    operation_type="suggest_metadata",
                    model_name=SUGGEST_MODEL,
                    prompt_tokens=usage["prompt_tokens"],
                    completion_tokens=usage["completion_tokens"],
                    total_tokens=usage["total_tokens"],
                    cost_usd=usage["cost_usd"],
                    dataset_id=None,
                    duration_ms=round(duration_ms, 2),
                )
            except Exception:
                # Usage logging is best-effort — never block the suggestion.
                pass

        # Normalise tags: strip + dedupe + cap to 5
        raw_tags = [str(t).strip() for t in result.get("tags", []) if isinstance(t, str)]
        normalised: list[str] = []
        for t in raw_tags:
            kebab = _kebab(t)
            if kebab and kebab not in normalised:
                normalised.append(kebab)
        result["tags"] = normalised[:5] or ["data"]
        result["dataset_name"] = _slug_name(result.get("dataset_name", "dataset"))
        result["source"] = "llm"
        return result
    except Exception as exc:
        log.warning("LLM suggest failed (%s) — falling back to heuristic", exc)
        return _fallback_suggestion(
            source_table=source_table,
            source_system=source_system,
            columns=columns,
        )
