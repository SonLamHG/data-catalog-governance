"""
Metadata generation service aligned with:
- ISO/IEC 11179 (Metadata Registries)
- ISO 15836 (Dublin Core)

The service can ingest records from multiple sources, extract metadata,
infer missing fields from available data, and optionally enrich results
using OpenAI structured output when configured.
"""

from __future__ import annotations

import csv
import errno
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Any

from app.ai.clients.openai_client import call_structured
from app.core.config import settings

DCAT3_SPEC_URI = "https://www.w3.org/TR/vocab-dcat-3/"
DEFAULT_MODEL = "gpt-4o-mini"
ENRICHMENT_MODEL = "gpt-4o"
ENRICHMENT_PROMPT_VERSION = "enrichment-v1"

def _load_enrichment_system_prompt() -> str:
    prompt_file = Path(__file__).parent.parent / "prompts" / "enrichment" / "system_v1.txt"
    return prompt_file.read_text(encoding="utf-8")

ENRICHMENT_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "business_description": {
            "type": "string",
            "description": "Mo ta business bang tieng Viet, 2-3 cau",
        },
        "tags": {
            "type": "array",
            "items": {"type": "string"},
            "description": "3-5 domain tags bang tieng Anh, lowercase",
        },
        "suggested_owner_team": {
            "type": "string",
            "description": "Ten team phu hop nhat de quan ly dataset nay",
        },
        "use_case_summary": {
            "type": "string",
            "description": "Tom tat use-case chinh bang tieng Viet, 1-2 cau",
        },
    },
    "required": [
        "business_description",
        "tags",
        "suggested_owner_team",
        "use_case_summary",
    ],
    "additionalProperties": False,
}

METADATA_ENRICH_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "description": {
            "type": "string",
            "description": "Improved dataset description",
        },
        "subject": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Keyword list",
        },
        "coverage": {
            "type": "string",
            "description": "Spatial/temporal coverage",
        },
        "relation": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Related datasets or references",
        },
        "quality_notes": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Quality observations",
        },
    },
    "required": ["description", "subject", "coverage", "relation", "quality_notes"],
    "additionalProperties": False,
}


def _to_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slug(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return clean or "dataset"


def _guess_type_from_records(records: list[dict[str, Any]]) -> str:
    if not records:
        return "Dataset"

    joined = " ".join(str(v).lower() for r in records[:20] for v in r.values())
    if any(k in joined for k in ["lat", "lon", "district", "province"]):
        return "Geospatial Dataset"
    if any(k in joined for k in ["price", "amount", "revenue", "cost"]):
        return "Economic Dataset"
    if any(k in joined for k in ["patient", "hospital", "diagnosis"]):
        return "Health Dataset"
    if any(k in joined for k in ["tweet", "post", "comment", "author"]):
        return "Social Media Dataset"
    return "Dataset"


def _guess_language(text: str) -> str:
    if re.search(r"[\u00C0-\u1EF9]", text):
        return "vi"
    return "en"


def _extract_keywords(records: list[dict[str, Any]], max_terms: int = 8) -> list[str]:
    bag: dict[str, int] = {}
    stop_words = {
        "the",
        "and",
        "for",
        "with",
        "from",
        "this",
        "that",
        "was",
        "were",
        "is",
        "are",
        "trong",
        "cua",
        "va",
        "cho",
        "du",
        "lieu",
    }

    for row in records[:200]:
        for value in row.values():
            if not isinstance(value, str):
                continue
            for token in re.findall(r"[a-zA-Z\u00C0-\u1EF9_]{3,}", value.lower()):
                if token in stop_words:
                    continue
                bag[token] = bag.get(token, 0) + 1

    top = sorted(bag.items(), key=lambda x: x[1], reverse=True)
    return [k for k, _ in top[:max_terms]]


def _infer_schema(records: list[dict[str, Any]]) -> dict[str, str]:
    schema: dict[str, str] = {}
    if not records:
        return schema

    keys = set()
    for row in records[:200]:
        keys.update(row.keys())

    for key in sorted(keys):
        sample = None
        for row in records:
            if key in row and row[key] is not None:
                sample = row[key]
                break

        if sample is None:
            schema[key] = "null"
        elif isinstance(sample, bool):
            schema[key] = "boolean"
        elif isinstance(sample, int):
            schema[key] = "integer"
        elif isinstance(sample, float):
            schema[key] = "number"
        elif isinstance(sample, dict):
            schema[key] = "object"
        elif isinstance(sample, list):
            schema[key] = "array"
        else:
            text = str(sample).strip()
            if re.fullmatch(r"[-+]?\d+", text):
                schema[key] = "integer"
            elif re.fullmatch(r"[-+]?\d*\.\d+", text):
                schema[key] = "number"
            elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) or re.fullmatch(
                r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?", text
            ):
                schema[key] = "datetime"
            else:
                schema[key] = "string"

    return schema


def _estimate_payload_metrics(records: list[dict[str, Any]]) -> tuple[int, str]:
    hasher = hashlib.sha256()
    size = 0

    hasher.update(b"[")
    size += 1
    for idx, record in enumerate(records):
        if idx:
            hasher.update(b",")
            size += 1
        chunk = json.dumps(record, ensure_ascii=False, default=str).encode("utf-8")
        hasher.update(chunk)
        size += len(chunk)
    hasher.update(b"]")
    size += 1

    return size, hasher.hexdigest()


def _build_columns_json(columns: list[Any]) -> str:
    payload = [
        {
            "column_name": getattr(col, "column_name", ""),
            "data_type": getattr(col, "data_type", ""),
            "nullable": bool(getattr(col, "nullable", True)),
            "description": getattr(col, "description", None),
        }
        for col in columns
    ]
    return json.dumps(payload, ensure_ascii=False)


def _build_enrichment_user_prompt(dataset: Any, columns: list[Any]) -> str:
    dataset_name = getattr(dataset, "name", "dataset")
    source_system = getattr(dataset, "source_system", "unknown")
    description = getattr(dataset, "description", "") or ""
    columns_json = _build_columns_json(columns)

    return (
        "Phan tich dataset sau va tao metadata business:\n\n"
        f"**Dataset**: {dataset_name}\n"
        f"**Source system**: {source_system}\n"
        f"**Technical description**: {description}\n\n"
        f"**Schema**:\n{columns_json}\n\n"
        "Tra ve ket qua theo dung JSON schema da dinh nghia."
    )


def _fallback_enrichment(dataset: Any, columns: list[Any]) -> dict[str, Any]:
    dataset_name = getattr(dataset, "name", "dataset")
    source_system = getattr(dataset, "source_system", "he thong")
    description = getattr(dataset, "description", "") or ""

    business_description = (
        f"Dataset {dataset_name} duoc thu thap tu he thong {source_system}. "
        "Day la nguon du lieu ky thuat phuc vu van hanh va phan tich nghiep vu. "
        f"Mo ta ky thuat: {description}".strip()
    )

    token_pool: list[str] = []
    token_pool.extend(re.findall(r"[a-zA-Z0-9_]{3,}", dataset_name.lower()))
    token_pool.extend(re.findall(r"[a-zA-Z0-9_]{3,}", source_system.lower()))
    for col in columns:
        token_pool.extend(re.findall(r"[a-zA-Z0-9_]{3,}", getattr(col, "column_name", "").lower()))
    tags = sorted({t.replace("_", "-") for t in token_pool})[:5] or ["data"]

    owner_name = None
    if getattr(dataset, "owner", None):
        owner_name = getattr(dataset.owner, "name", None)

    return {
        "business_description": business_description,
        "tags": tags,
        "suggested_owner_team": owner_name or "data-steward",
        "use_case_summary": business_description,
    }


def generate_enrichment(dataset: Any, columns: list[Any], db: Any = None) -> dict[str, Any]:
    """Generate enrichment fields using the AI prompt template."""
    if not settings.OPENAI_API_KEY:
        return _fallback_enrichment(dataset, columns)

    import time
    t0 = time.perf_counter()
    result, usage = call_structured(
        system_prompt=_load_enrichment_system_prompt(),
        user_prompt=_build_enrichment_user_prompt(dataset, columns),
        json_schema=ENRICHMENT_JSON_SCHEMA,
        schema_name="enrichment_result",
        model=ENRICHMENT_MODEL,
        temperature=0.3,
        include_usage=True,
    )
    duration_ms = (time.perf_counter() - t0) * 1000

    if db is not None:
        try:
            from app.repositories.ai_usage_repo import create_log
            create_log(
                db,
                operation_type="enrichment",
                model_name=ENRICHMENT_MODEL,
                prompt_tokens=usage["prompt_tokens"],
                completion_tokens=usage["completion_tokens"],
                total_tokens=usage["total_tokens"],
                cost_usd=usage["cost_usd"],
                dataset_id=getattr(dataset, "id", None),
                duration_ms=round(duration_ms, 2),
            )
        except Exception as _exc:
            pass

    return result


def generate_full_metadata(dataset: Any, columns: list[Any]) -> dict[str, Any]:
    """Generate full metadata bundle with LLM enrichment indicators."""
    # Build DataSource from dataset + columns
    source = build_source_from_dataset(
        dataset,
        columns,
        source_type="catalog",
        uri=None,
        owner=getattr(dataset.owner, "name", None) if getattr(dataset, "owner", None) else None,
    )
    
    # Generate full metadata using MetadataGenerationService
    service = MetadataGenerationService(enable_llm_enrichment=bool(settings.OPENAI_API_KEY))
    bundle = service.generate(
        dataset_name=getattr(dataset, "name", "dataset"),
        sources=[source],
    )
    
    return bundle.to_dict()


@dataclass
class DataSource:
    """Normalized source payload for metadata generation."""

    source_name: str
    source_type: str
    records: list[dict[str, Any]]
    uri: str | None = None
    owner: str | None = None
    license: str | None = None
    update_frequency: str | None = None
    contact_name: str | None = None
    contact_email: str | None = None
    theme: list[str] = field(default_factory=list)
    media_type: str | None = None
    byte_size: int | None = None
    checksum_sha256: str | None = None
    collected_at: str = field(default_factory=_now_iso)


class MetadataExtractor:
    """Extract normalized tabular records from heterogeneous payloads."""

    @staticmethod
    def _from_json_string(payload: str) -> list[dict[str, Any]]:
        try:
            data = json.loads(payload)
        except Exception:
            return []

        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        if isinstance(data, dict):
            if isinstance(data.get("records"), list):
                return [x for x in data["records"] if isinstance(x, dict)]
            return [data]
        return []

    @staticmethod
    def _from_csv_string(payload: str) -> list[dict[str, Any]]:
        try:
            reader = csv.DictReader(io.StringIO(payload))
            return [dict(row) for row in reader]
        except Exception:
            return []

    @staticmethod
    def extract_records(payload: Any) -> list[dict[str, Any]]:
        """
        Convert input payload into list[dict].

        Supported payloads:
        - list[dict]
        - dict (single record or {'records': [...]})
        - JSON string
        - CSV string
        """
        if payload is None:
            return []

        if isinstance(payload, list):
            return [x for x in payload if isinstance(x, dict)]

        if isinstance(payload, dict):
            if isinstance(payload.get("records"), list):
                return [x for x in payload["records"] if isinstance(x, dict)]
            return [payload]

        if isinstance(payload, str):
            text = payload.strip()
            if not text:
                return []

            if text.startswith("{") or text.startswith("["):
                rows = MetadataExtractor._from_json_string(text)
                if rows:
                    return rows

            rows = MetadataExtractor._from_csv_string(text)
            if rows:
                return rows

        return []

    @staticmethod
    def build_source(
        source_name: str,
        source_type: str,
        payload: Any,
        uri: str | None = None,
        owner: str | None = None,
        license: str | None = None,
        update_frequency: str | None = None,
        contact_name: str | None = None,
        contact_email: str | None = None,
        theme: list[str] | None = None,
        media_type: str | None = None,
        byte_size: int | None = None,
        checksum_sha256: str | None = None,
    ) -> DataSource:
        """Create DataSource from raw payload."""
        records = MetadataExtractor.extract_records(payload)
        payload_size, payload_checksum = _estimate_payload_metrics(records)
        return DataSource(
            source_name=source_name,
            source_type=source_type,
            records=records,
            uri=uri,
            owner=owner,
            license=license,
            update_frequency=update_frequency,
            contact_name=contact_name,
            contact_email=contact_email,
            theme=theme or [],
            media_type=media_type,
            byte_size=byte_size if byte_size is not None else payload_size,
            checksum_sha256=(
                checksum_sha256
                if checksum_sha256
                else payload_checksum
            ),
        )


@dataclass
class DublinCoreMetadata:
    """Core elements from ISO 15836 (Dublin Core)."""

    title: str
    creator: str
    subject: list[str]
    description: str
    publisher: str
    contributor: list[str]
    date: str
    type: str
    format: str
    identifier: str
    source: str
    language: str
    relation: list[str]
    coverage: str
    rights: str


@dataclass
class Iso11179DataElement:
    """A pragmatic data element model inspired by ISO/IEC 11179."""

    administered_item_identifier: str
    registration_authority: str
    registration_status: str
    version: str
    designation: str
    definition: str
    object_class_term: str
    property_term: str
    representation_term: str
    data_type: str
    value_domain: dict[str, Any]
    steward: str
    workflow: dict[str, Any]


@dataclass
class MetadataBundle:
    """Final output bundle combining Dublin Core and ISO 11179 elements."""

    dataset_id: str
    dataset_name: str
    generated_at: str
    source_summary: dict[str, Any]
    dublin_core: DublinCoreMetadata
    iso_11179_elements: list[Any]
    metadata_registry: dict[str, Any]
    dcat: dict[str, Any]
    llm_generated: dict[str, Any]
    quality_notes: list[str]
    provenance: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        iso_items: list[dict[str, Any]] = []
        for item in self.iso_11179_elements:
            if hasattr(item, "__dict__"):
                iso_items.append(item.__dict__)
            else:
                iso_items.append(dict(item))

        return {
            "dataset_id": self.dataset_id,
            "dataset_name": self.dataset_name,
            "generated_at": self.generated_at,
            "source_summary": self.source_summary,
            "dublin_core": self.dublin_core.__dict__,
            "iso_11179_elements": iso_items,
            "metadata_registry": self.metadata_registry,
            "dcat": self.dcat,
            "llm_generated": self.llm_generated,
            "quality_notes": self.quality_notes,
            "provenance": self.provenance,
        }


class MetadataMerger(ABC):
    """Abstraction for composing records from multiple sources."""

    @abstractmethod
    def merge(self, sources: list[DataSource]) -> list[dict[str, Any]]:
        raise NotImplementedError


class DublinCoreBuilder(ABC):
    """Abstraction for building Dublin Core metadata."""

    @abstractmethod
    def build(
        self,
        dataset_id: str,
        dataset_name: str,
        sources: list[DataSource],
        records: list[dict[str, Any]],
    ) -> DublinCoreMetadata:
        raise NotImplementedError


class Iso11179Builder(ABC):
    """Abstraction for building ISO/IEC 11179 elements."""

    @abstractmethod
    def build(
        self,
        dataset_id: str,
        schema: dict[str, str],
        records: list[dict[str, Any]],
        steward: str,
    ) -> list[Iso11179DataElement]:
        raise NotImplementedError


class DcatBuilder(ABC):
    """Abstraction for building DCAT output."""

    @abstractmethod
    def build(
        self,
        dataset_id: str,
        dataset_name: str,
        generated_at: str,
        sources: list[DataSource],
        dublin_core: DublinCoreMetadata,
        registry_bindings: list[dict[str, Any]],
        contact_point: dict[str, str],
        themes: list[str],
    ) -> dict[str, Any]:
        raise NotImplementedError


class MetadataRegistry(ABC):
    """Abstraction for ISO/IEC 11179 metadata registry operations."""

    @abstractmethod
    def register(
        self,
        dataset_id: str,
        elements: list[Iso11179DataElement],
    ) -> dict[str, Any]:
        raise NotImplementedError


class QualityNotesBuilder(ABC):
    """Abstraction for data quality note generation."""

    @abstractmethod
    def build(
        self,
        sources: list[DataSource],
        records: list[dict[str, Any]],
        schema: dict[str, str],
    ) -> list[str]:
        raise NotImplementedError


class MetadataEnricher(ABC):
    """Abstraction for metadata enrichment (rule-based or LLM)."""

    @abstractmethod
    def enrich(
        self,
        draft: dict[str, Any],
        sample_records: list[dict[str, Any]],
    ) -> dict[str, Any]:
        raise NotImplementedError


class DefaultMetadataMerger(MetadataMerger):
    """Default source merger with source lineage tagging."""

    def merge(self, sources: list[DataSource]) -> list[dict[str, Any]]:
        merged: list[dict[str, Any]] = []
        for src in sources:
            for row in src.records:
                row_copy = dict(row)
                row_copy["_source"] = src.source_name
                merged.append(row_copy)
        return merged


class DefaultDublinCoreBuilder(DublinCoreBuilder):
    """Default Dublin Core builder."""

    def build(
        self,
        dataset_id: str,
        dataset_name: str,
        sources: list[DataSource],
        records: list[dict[str, Any]],
    ) -> DublinCoreMetadata:
        text_blob = " ".join(str(v) for r in records[:200] for v in r.values())
        language = _guess_language(text_blob)
        subjects = _extract_keywords(records)

        owner = next((s.owner for s in sources if s.owner), "Unknown Owner")
        source_uris = [s.uri for s in sources if s.uri]
        licenses = [s.license for s in sources if s.license]

        return DublinCoreMetadata(
            title=dataset_name,
            creator=owner,
            subject=subjects or ["data"],
            description=(
                f"Dataset '{dataset_name}' is integrated from {len(sources)} source(s) "
                "and prepared for analytics and governance use cases."
            ),
            publisher=owner,
            contributor=[s.source_name for s in sources],
            date=_now_iso(),
            type=_guess_type_from_records(records),
            format="application/json",
            identifier=dataset_id,
            source=", ".join(source_uris) if source_uris else "internal",
            language=language,
            relation=[],
            coverage="Not specified",
            rights=", ".join(sorted(set(licenses))) if licenses else "Not specified",
        )


class DefaultIso11179Builder(Iso11179Builder):
    """Default ISO/IEC 11179 element builder."""

    def _build_value_domain(
        self,
        field_name: str,
        field_type: str,
        records: list[dict[str, Any]],
    ) -> dict[str, Any]:
        values = [row.get(field_name) for row in records if row.get(field_name) not in (None, "")]
        constraints: dict[str, Any] = {}

        if not values:
            return {
                "datatype": field_type,
                "format": "unknown",
                "constraints": constraints,
            }

        unique_values = sorted({str(v) for v in values})
        if field_type in ("string", "datetime") and 0 < len(unique_values) <= 12:
            constraints["enum"] = unique_values

        if field_type in ("integer", "number"):
            numeric_values: list[float] = []
            for value in values:
                try:
                    numeric_values.append(float(value))
                except Exception:
                    pass
            if numeric_values:
                constraints["range"] = {
                    "min": min(numeric_values),
                    "max": max(numeric_values),
                }

        if field_name.endswith("_id"):
            constraints["regex"] = r"^[A-Za-z0-9_-]{1,64}$"
        elif "email" in field_name:
            constraints["regex"] = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
        elif field_type == "datetime":
            constraints["regex"] = r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2})?)?$"

        return {
            "datatype": field_type,
            "format": "iso8601" if field_type == "datetime" else "n/a",
            "constraints": constraints,
        }

    def build(
        self,
        dataset_id: str,
        schema: dict[str, str],
        records: list[dict[str, Any]],
        steward: str,
    ) -> list[Iso11179DataElement]:
        elements: list[Iso11179DataElement] = []
        for idx, (field_name, field_type) in enumerate(schema.items(), start=1):
            object_class = "Record"
            property_term = field_name.replace("_", " ").strip().title()

            if field_name.endswith("_id") or field_name == "id":
                representation = "Identifier"
            elif "date" in field_name or "time" in field_name or field_type == "datetime":
                representation = "DateTime"
            elif field_type in ("integer", "number"):
                representation = "Measure"
            else:
                representation = "Text"

            elements.append(
                Iso11179DataElement(
                    administered_item_identifier=f"{dataset_id}-DE-{idx:03d}",
                    registration_authority="Internal Data Governance Board",
                    registration_status="Recorded",
                    version="1.0.0",
                    designation=field_name,
                    definition=f"Data element representing '{property_term}'.",
                    object_class_term=object_class,
                    property_term=property_term,
                    representation_term=representation,
                    data_type=field_type,
                    value_domain=self._build_value_domain(field_name, field_type, records),
                    steward=steward,
                    workflow={
                        "lifecycle": [
                            "Candidate",
                            "Recorded",
                            "Qualified",
                            "Standardized",
                            "Retired",
                        ],
                        "current_state": "Recorded",
                        "registered_at": _now_iso(),
                    },
                )
            )
        return elements


class DefaultQualityNotesBuilder(QualityNotesBuilder):
    """Default quality notes computation."""

    def build(
        self,
        sources: list[DataSource],
        records: list[dict[str, Any]],
        schema: dict[str, str],
    ) -> list[str]:
        notes: list[str] = []

        if not sources:
            notes.append("No input source was provided.")
            return notes

        if not records:
            notes.append("All sources are empty; metadata generated from source headers only.")
            return notes

        for src in sources:
            if not src.license:
                notes.append(f"Source '{src.source_name}' does not declare a license.")
            if not src.owner:
                notes.append(f"Source '{src.source_name}' does not declare an owner.")

        if len(schema) < 3:
            notes.append("Dataset has very few attributes; semantic richness may be limited.")

        total_cells = 0
        null_cells = 0
        for row in records[:500]:
            for k in schema.keys():
                total_cells += 1
                if row.get(k) is None or row.get(k) == "":
                    null_cells += 1

        if total_cells and (null_cells / total_cells) >= 0.3:
            notes.append(
                f"High missing-value ratio detected ({(null_cells / total_cells):.1%}); "
                "consider data quality remediation."
            )

        return notes


class DefaultDcatBuilder(DcatBuilder):
    """Default DCAT builder."""

    def build(
        self,
        dataset_id: str,
        dataset_name: str,
        generated_at: str,
        sources: list[DataSource],
        dublin_core: DublinCoreMetadata,
        registry_bindings: list[dict[str, Any]],
        contact_point: dict[str, str],
        themes: list[str],
    ) -> dict[str, Any]:
        landing_page: str | None = None
        for src in sources:
            if src.uri and src.uri.startswith(("http://", "https://")):
                landing_page = src.uri
                break

        distributions: list[dict[str, Any]] = []
        for idx, src in enumerate(sources, start=1):
            dist: dict[str, Any] = {
                "@id": f"urn:distribution:{dataset_id}:{idx}",
                "@type": "dcat:Distribution",
                "dct:title": src.source_name,
                "dct:format": src.source_type,
            }
            if src.uri:
                dist["dcat:accessURL"] = src.uri
            if src.license:
                dist["dct:license"] = src.license
            if src.update_frequency:
                dist["dct:accrualPeriodicity"] = src.update_frequency
            if src.media_type:
                dist["dcat:mediaType"] = src.media_type
            if src.byte_size is not None:
                dist["dcat:byteSize"] = src.byte_size
            if src.checksum_sha256:
                dist["spdx:checksum"] = {
                    "@type": "spdx:Checksum",
                    "spdx:algorithm": "SHA-256",
                    "spdx:checksumValue": src.checksum_sha256,
                }
            distributions.append(dist)

        dcat_dataset: dict[str, Any] = {
            "@context": {
                "dcat": "http://www.w3.org/ns/dcat#",
                "dct": "http://purl.org/dc/terms/",
                "foaf": "http://xmlns.com/foaf/0.1/",
                "mdr": "https://example.org/metadata-registry#",
                "vcard": "http://www.w3.org/2006/vcard/ns#",
                "spdx": "http://spdx.org/rdf/terms#",
                "xsd": "http://www.w3.org/2001/XMLSchema#",
            },
            "@id": f"urn:dataset:{dataset_id}",
            "@type": "dcat:Dataset",
            "dct:identifier": dataset_id,
            "dct:title": dublin_core.title,
            "dct:description": dublin_core.description,
            "dct:conformsTo": {"@id": DCAT3_SPEC_URI},
            "dct:issued": dublin_core.date,
            "dct:modified": generated_at,
            "dct:language": dublin_core.language,
            "dct:publisher": {
                "@type": "foaf:Agent",
                "foaf:name": dublin_core.publisher,
            },
            "dcat:keyword": dublin_core.subject,
            "dct:license": dublin_core.rights,
            "dct:spatial": dublin_core.coverage,
            "dcat:distribution": distributions,
        }

        if themes:
            dcat_dataset["dcat:theme"] = themes

        if contact_point:
            dcat_dataset["dcat:contactPoint"] = {
                "@type": "vcard:Kind",
                "vcard:fn": contact_point.get("name", "Data Steward"),
                "vcard:hasEmail": contact_point.get("email"),
            }

        if landing_page:
            dcat_dataset["dcat:landingPage"] = landing_page

        if dublin_core.relation:
            dcat_dataset["dct:relation"] = dublin_core.relation

        if registry_bindings:
            dcat_dataset["mdr:dataElementBindings"] = registry_bindings

        return dcat_dataset


class DefaultMetadataRegistry(MetadataRegistry):
    """Simple in-memory ISO/IEC 11179 registry projection for dataset fields."""

    def __init__(self, store_path: str | None = None):
        default_path = Path(__file__).resolve().parents[2] / ".mdr_registry_store.json"
        self.store_path = Path(store_path) if store_path else default_path

    def _lock_path(self) -> Path:
        return self.store_path.with_suffix(self.store_path.suffix + ".lock")

    def _acquire_lock(self, timeout_seconds: float = 5.0) -> int:
        lock_path = self._lock_path()
        deadline = time.monotonic() + timeout_seconds
        while True:
            try:
                fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
                os.write(fd, str(os.getpid()).encode("utf-8"))
                return fd
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Metadata registry lock timeout: {lock_path}")
                time.sleep(0.05)

    def _release_lock(self, fd: int) -> None:
        lock_path = self._lock_path()
        try:
            os.close(fd)
        finally:
            try:
                lock_path.unlink(missing_ok=True)
            except OSError as exc:
                if exc.errno != errno.ENOENT:
                    raise

    def _load_store(self) -> dict[str, Any]:
        if not self.store_path.exists():
            return {
                "next_id": 1,
                "canonical_index": {},
                "canonical_items": {},
                "dataset_bindings": {},
            }
        try:
            return json.loads(self.store_path.read_text(encoding="utf-8"))
        except Exception:
            return {
                "next_id": 1,
                "canonical_index": {},
                "canonical_items": {},
                "dataset_bindings": {},
            }

    def _save_store(self, store: dict[str, Any]) -> None:
        payload = _to_json(store)
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            delete=False,
            dir=str(self.store_path.parent),
            prefix=self.store_path.name,
            suffix=".tmp",
        ) as tmp:
            tmp.write(payload)
            tmp_path = Path(tmp.name)
        tmp_path.replace(self.store_path)

    def register(
        self,
        dataset_id: str,
        elements: list[Iso11179DataElement],
    ) -> dict[str, Any]:
        lock_fd = self._acquire_lock()
        try:
            store = self._load_store()
            canonical_index = store.setdefault("canonical_index", {})
            canonical_items_store = store.setdefault("canonical_items", {})
            dataset_bindings_store = store.setdefault("dataset_bindings", {})

            canonical_map: dict[str, str] = dict(canonical_index)
            canonical_items: list[dict[str, Any]] = []
            bindings: list[dict[str, Any]] = []

            for element in elements:
                canonical_key = (
                    f"{element.object_class_term.lower()}::"
                    f"{element.property_term.lower()}::"
                    f"{element.representation_term.lower()}::"
                    f"{element.data_type.lower()}"
                )
                canonical_id = canonical_map.get(canonical_key)
                if not canonical_id:
                    canonical_id = f"mdr-ce-{int(store.get('next_id', 1)):06d}"
                    store["next_id"] = int(store.get("next_id", 1)) + 1
                    canonical_map[canonical_key] = canonical_id

                    canonical_items_store[canonical_id] = {
                        "registry_item_id": canonical_id,
                        "definition": element.definition,
                        "object_class_term": element.object_class_term,
                        "property_term": element.property_term,
                        "representation_term": element.representation_term,
                        "data_type": element.data_type,
                        "registration_status": element.registration_status,
                        "version": element.version,
                        "steward": element.steward,
                        "workflow": element.workflow,
                    }

                    canonical_items.append(
                        dict(canonical_items_store[canonical_id])
                    )
                elif canonical_id in canonical_items_store:
                    canonical_items.append(dict(canonical_items_store[canonical_id]))

                bindings.append(
                    {
                        "column_name": element.designation,
                        "registry_item_id": canonical_id,
                    }
                )

            store["canonical_index"] = canonical_map
            dataset_bindings_store[dataset_id] = bindings
            self._save_store(store)
        finally:
            self._release_lock(lock_fd)

        return {
            "registry_id": f"mdr-{dataset_id}",
            "standard": "ISO/IEC 11179",
            "registration_authority": "Internal Data Governance Board",
            "registered_items": len(elements),
            "canonical_items": len(canonical_map),
            "canonical_registry_items": sorted(
                {item["registry_item_id"]: item for item in canonical_items}.values(),
                key=lambda x: x["registry_item_id"],
            ),
            "data_element_bindings": bindings,
            "registry_store": str(self.store_path),
        }


class LLMMetadataEnricher(MetadataEnricher):
    """Best-effort LLM enricher for missing metadata fields."""

    def __init__(self, model: str | None = None):
        self.model = model or DEFAULT_MODEL

    def _build_prompt(
        self,
        draft: dict[str, Any],
        sample_records: list[dict[str, Any]],
    ) -> str:
        return (
            "You are a metadata specialist. Improve and complete missing metadata "
            "for a dataset using ISO/IEC 11179 and Dublin Core principles. "
            "Return JSON only with keys: description, subject, coverage, relation, "
            "quality_notes.\n\n"
            f"DRAFT_METADATA={_to_json(draft)}\n"
            f"SAMPLE_RECORDS={_to_json(sample_records[:15])}"
        )

    def enrich(
        self,
        draft: dict[str, Any],
        sample_records: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if not settings.OPENAI_API_KEY:
            return {}

        prompt = self._build_prompt(draft, sample_records)

        try:
            return call_structured(
                system_prompt="You output strict JSON only.",
                user_prompt=prompt,
                json_schema=METADATA_ENRICH_JSON_SCHEMA,
                schema_name="metadata_enrichment",
                model=self.model,
                temperature=0.2,
            )
        except Exception:
            return {}


class NoopMetadataEnricher(MetadataEnricher):
    """Fallback enricher for deterministic non-LLM execution."""

    def enrich(
        self,
        draft: dict[str, Any],
        sample_records: list[dict[str, Any]],
    ) -> dict[str, Any]:
        _ = draft, sample_records
        return {}


class MetadataGenerationService:
    """
    Multi-source metadata generation service.

    Workflow:
    1) Normalize and merge records from all sources.
    2) Extract structural and descriptive metadata.
    3) Infer missing metadata from heuristics.
    4) Optionally enrich missing fields via LLM.
    5) Emit Dublin Core + ISO 11179-aligned bundle.
    """

    def __init__(
        self,
        enable_llm_enrichment: bool = True,
        compact_mode: bool = True,
        merger: MetadataMerger | None = None,
        dublin_core_builder: DublinCoreBuilder | None = None,
        iso_builder: Iso11179Builder | None = None,
        registry: MetadataRegistry | None = None,
        dcat_builder: DcatBuilder | None = None,
        quality_builder: QualityNotesBuilder | None = None,
        enricher: MetadataEnricher | None = None,
    ):
        self.enable_llm_enrichment = enable_llm_enrichment
        self.compact_mode = compact_mode
        self.merger = merger or DefaultMetadataMerger()
        self.dublin_core_builder = dublin_core_builder or DefaultDublinCoreBuilder()
        self.iso_builder = iso_builder or DefaultIso11179Builder()
        self.registry = registry or DefaultMetadataRegistry()
        self.dcat_builder = dcat_builder or DefaultDcatBuilder()
        self.quality_builder = quality_builder or DefaultQualityNotesBuilder()
        if enricher:
            self.enricher = enricher
        else:
            self.enricher = LLMMetadataEnricher() if enable_llm_enrichment else NoopMetadataEnricher()

    def generate(
        self,
        dataset_name: str,
        sources: list[DataSource],
    ) -> MetadataBundle:
        records = self.merger.merge(sources)
        dataset_id = f"ds-{_slug(dataset_name)}"
        generated_at = _now_iso()
        schema = _infer_schema(records)

        dublin_core = self.dublin_core_builder.build(
            dataset_id=dataset_id,
            dataset_name=dataset_name,
            sources=sources,
            records=records,
        )

        steward = dublin_core.publisher or "Data Governance Team"

        iso_elements = self.iso_builder.build(
            dataset_id=dataset_id,
            schema=schema,
            records=records,
            steward=steward,
        )

        if self.compact_mode:
            iso_output: list[dict[str, Any]] = [
                {
                    "designation": e.designation,
                    "registry_item_id": e.administered_item_identifier,
                    "data_type": e.data_type,
                    "value_domain": {
                        "datatype": e.value_domain.get("datatype"),
                        "constraints": e.value_domain.get("constraints", {}),
                    },
                }
                for e in iso_elements
            ]
        else:
            iso_output = [e.__dict__ for e in iso_elements]

        metadata_registry = self.registry.register(dataset_id=dataset_id, elements=iso_elements)
        notes = self.quality_builder.build(sources=sources, records=records, schema=schema)
        llm_generated: dict[str, Any] = {
            "enabled": self.enable_llm_enrichment,
            "model": self.model_name,
            "fields": [],
        }

        if self.enable_llm_enrichment:
            before_state = {
                "description": dublin_core.description,
                "coverage": dublin_core.coverage,
                "subject": list(dublin_core.subject),
                "relation": list(dublin_core.relation),
                "quality_notes": list(notes),
            }

            draft = {
                "title": dublin_core.title,
                "description": dublin_core.description,
                "subject": dublin_core.subject,
                "coverage": dublin_core.coverage,
                "relation": dublin_core.relation,
                "quality_notes": notes,
            }
            enriched = self.enricher.enrich(draft=draft, sample_records=records)

            if isinstance(enriched.get("description"), str) and enriched["description"].strip():
                dublin_core.description = enriched["description"].strip()
                if dublin_core.description != before_state["description"]:
                    llm_generated["fields"].append("dublin_core.description")
            if isinstance(enriched.get("coverage"), str) and enriched["coverage"].strip():
                dublin_core.coverage = enriched["coverage"].strip()
                if dublin_core.coverage != before_state["coverage"]:
                    llm_generated["fields"].append("dublin_core.coverage")
            if isinstance(enriched.get("subject"), list) and enriched["subject"]:
                dublin_core.subject = [str(x) for x in enriched["subject"]][:12]
                if dublin_core.subject != before_state["subject"]:
                    llm_generated["fields"].append("dublin_core.subject")
            if isinstance(enriched.get("relation"), list):
                dublin_core.relation = [str(x) for x in enriched["relation"]][:12]
                if dublin_core.relation != before_state["relation"]:
                    llm_generated["fields"].append("dublin_core.relation")
            if isinstance(enriched.get("quality_notes"), list):
                notes.extend(str(x) for x in enriched["quality_notes"])
                if list(notes) != before_state["quality_notes"]:
                    llm_generated["fields"].append("quality_notes")

        llm_generated["fields"] = sorted(set(llm_generated["fields"]))
        llm_generated["count"] = len(llm_generated["fields"])

        contact_point = {}
        for source in sources:
            if source.contact_name or source.contact_email:
                contact_point = {
                    "name": source.contact_name or source.owner or "Data Steward",
                    "email": source.contact_email,
                }
                break
        if not contact_point:
            contact_point = {
                "name": dublin_core.publisher,
                "email": None,
            }

        themes = sorted({theme for source in sources for theme in source.theme})

        dcat = self.dcat_builder.build(
            dataset_id=dataset_id,
            dataset_name=dataset_name,
            generated_at=generated_at,
            sources=sources,
            dublin_core=dublin_core,
            registry_bindings=metadata_registry.get("data_element_bindings", []),
            contact_point=contact_point,
            themes=themes,
        )

        return MetadataBundle(
            dataset_id=dataset_id,
            dataset_name=dataset_name,
            generated_at=generated_at,
            source_summary={
                "source_count": len(sources),
                "record_count": len(records),
                "sources": [
                    {
                        "source_name": s.source_name,
                        "source_type": s.source_type,
                        "uri": s.uri,
                        "owner": s.owner,
                        "license": s.license,
                        "update_frequency": s.update_frequency,
                        "contact_name": s.contact_name,
                        "contact_email": s.contact_email,
                        "theme": s.theme,
                        "media_type": s.media_type,
                        "byte_size": s.byte_size,
                        "checksum_sha256": s.checksum_sha256,
                        "collected_at": s.collected_at,
                        "record_count": len(s.records),
                    }
                    for s in sources
                ],
                "schema": schema,
            },
            dublin_core=dublin_core,
            iso_11179_elements=iso_output,
            metadata_registry=metadata_registry,
            dcat=dcat,
            llm_generated=llm_generated,
            quality_notes=list(dict.fromkeys(notes)),
            provenance={
                "generator": "MetadataGenerationService",
                "llm_enrichment": self.enable_llm_enrichment,
                "llm_model": self.model_name,
                "standards": ["ISO/IEC 11179", "ISO 15836", "DCAT-3"],
                "compact_mode": self.compact_mode,
                "execution_env": {
                    "python": os.getenv("PYTHON_VERSION", "unknown"),
                },
            },
        )

    @property
    def model_name(self) -> str | None:
        if not self.enable_llm_enrichment:
            return None
        if isinstance(self.enricher, LLMMetadataEnricher):
            return self.enricher.model
        return DEFAULT_MODEL


# ---------------------------------------------------------------------------
# Backend integration helpers
# ---------------------------------------------------------------------------


def build_source_from_dataset(
    dataset,
    columns,
    *,
    source_type: str = "catalog",
    uri: str | None = None,
    owner: str | None = None,
    license: str | None = None,
    update_frequency: str | None = None,
    contact_name: str | None = None,
    contact_email: str | None = None,
    theme: list[str] | None = None,
    media_type: str | None = None,
    byte_size: int | None = None,
    checksum_sha256: str | None = None,
    sample_records: list[dict[str, Any]] | None = None,
) -> DataSource:
    """Build a DataSource from backend Dataset + columns (no raw records required)."""
    records = sample_records or []
    if not records:
        placeholder: dict[str, Any] = {}
        for col in columns or []:
            value = getattr(col, "sample_hint", None)
            placeholder[getattr(col, "column_name", "col")] = value
        if placeholder:
            records = [placeholder]

    owner_name = owner
    if not owner_name and getattr(dataset, "owner", None):
        owner_name = getattr(dataset.owner, "name", None)

    return DataSource(
        source_name=getattr(dataset, "name", "dataset"),
        source_type=source_type,
        records=records,
        uri=uri,
        owner=owner_name,
        license=license,
        update_frequency=update_frequency,
        contact_name=contact_name,
        contact_email=contact_email,
        theme=theme or [],
        media_type=media_type,
        byte_size=byte_size,
        checksum_sha256=checksum_sha256,
    )


def generate_metadata(
    dataset_name: str,
    sources: list[DataSource],
    enable_llm_enrichment: bool = True,
) -> dict[str, Any]:
    """Convenience function to generate metadata as a serializable dict."""
    service = MetadataGenerationService(enable_llm_enrichment=enable_llm_enrichment)
    return service.generate(dataset_name=dataset_name, sources=sources).to_dict()


def generate_dcat(
    dataset_name: str,
    sources: list[DataSource],
    enable_llm_enrichment: bool = True,
) -> dict[str, Any]:
    """Convenience function to generate DCAT document only."""
    metadata = generate_metadata(
        dataset_name=dataset_name,
        sources=sources,
        enable_llm_enrichment=enable_llm_enrichment,
    )
    return metadata["dcat"]
