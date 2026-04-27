"""Build OpenLineage 2.0.2 RunEvent JSON from a `LineageEdge`.

Spec: https://openlineage.io/spec/2-0-2/OpenLineage.json
columnLineage facet spec: https://openlineage.io/spec/facets/1-1-0/ColumnLineageDatasetFacet.json
"""

from sqlalchemy.orm import Session

from app.models.lineage import ColumnLineageEdge, LineageEdge
from app.repositories import column_lineage_repo

OPENLINEAGE_PRODUCER = "https://github.com/anthropic/A20-App-024"
OPENLINEAGE_SCHEMA_URL = "https://openlineage.io/spec/2-0-2/OpenLineage.json"
COLUMN_LINEAGE_FACET_SCHEMA = (
    "https://openlineage.io/spec/facets/1-1-0/ColumnLineageDatasetFacet.json"
)
INTERNAL_NAMESPACE = "ai20k.datasets"


def _input_namespace_for(edge: LineageEdge) -> str:
    if edge.source_dataset_id is not None:
        return INTERNAL_NAMESPACE
    # External source — prefix scheme so consumers can distinguish
    return f"external://{edge.source_system}"


def _input_name_for(edge: LineageEdge) -> str:
    if edge.source_dataset is not None:
        return edge.source_dataset.slug or edge.source_dataset.name
    return edge.source_reference or edge.source_system


def _build_column_lineage_facet(
    edge: LineageEdge, mappings: list[ColumnLineageEdge]
) -> dict:
    """Produce a columnLineage facet keyed by target field name."""
    fields: dict[str, dict] = {}
    input_namespace = _input_namespace_for(edge)
    input_name = _input_name_for(edge)

    for m in mappings:
        if m.target_column is None:
            continue
        target_name = m.target_column.column_name

        # Source field name resolution: internal column has its own name; external uses field_name
        if m.source_column is not None:
            source_field_name = m.source_column.column_name
        elif m.source_field_name:
            source_field_name = m.source_field_name
        else:
            # Skip mappings without a usable source identifier
            continue

        field_entry = fields.setdefault(
            target_name,
            {
                "inputFields": [],
                "transformationDescription": m.transformation_description or "",
                "transformationType": m.transformation_type.upper(),
            },
        )
        field_entry["inputFields"].append(
            {
                "namespace": input_namespace,
                "name": input_name,
                "field": source_field_name,
            }
        )

    if not fields:
        return {}

    return {
        "_producer": OPENLINEAGE_PRODUCER,
        "_schemaURL": COLUMN_LINEAGE_FACET_SCHEMA,
        "fields": fields,
    }


def build_run_event(db: Session, edge: LineageEdge) -> dict:
    """Build a complete OpenLineage RunEvent payload for a single edge.

    Treats edge.created_at as the COMPLETE event timestamp. Pulls column-level
    mappings (if any) and packages them as a `columnLineage` facet on the output.
    """
    if edge.run_id is None:
        # Edges without run_id are likely legacy rows that escaped backfill.
        # Generate a deterministic-ish placeholder rather than fail.
        run_id = "00000000-0000-0000-0000-000000000000"
    else:
        run_id = str(edge.run_id)

    job_namespace = edge.job_namespace or "ai20k.unknown"
    job_name = edge.job_name or "unknown_job"

    output_facets: dict = {}
    column_mappings = column_lineage_repo.get_by_lineage_edge(db, edge.id)
    if column_mappings:
        cl_facet = _build_column_lineage_facet(edge, column_mappings)
        if cl_facet:
            output_facets["columnLineage"] = cl_facet

    target = edge.target_dataset
    target_name = target.slug if target and target.slug else (target.name if target else f"dataset_{edge.target_dataset_id}")

    # SQL facet on the run if transformation_sql is captured
    run_facets: dict = {}
    if edge.transformation_sql:
        run_facets["sql"] = {
            "_producer": OPENLINEAGE_PRODUCER,
            "_schemaURL": "https://openlineage.io/spec/facets/1-0-0/SQLJobFacet.json",
            "query": edge.transformation_sql,
        }

    return {
        "eventType": "COMPLETE",
        "eventTime": edge.created_at.isoformat() if edge.created_at else None,
        "producer": OPENLINEAGE_PRODUCER,
        "schemaURL": OPENLINEAGE_SCHEMA_URL,
        "run": {"runId": run_id, "facets": run_facets},
        "job": {"namespace": job_namespace, "name": job_name, "facets": {}},
        "inputs": [
            {
                "namespace": _input_namespace_for(edge),
                "name": _input_name_for(edge),
                "facets": {},
            }
        ],
        "outputs": [
            {
                "namespace": INTERNAL_NAMESPACE,
                "name": target_name,
                "facets": output_facets,
            }
        ],
    }
