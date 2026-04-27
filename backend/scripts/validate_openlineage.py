"""Validate every edge's OpenLineage event against the official 2.0.2 JSON Schema.

Usage:  python -m scripts.validate_openlineage [--limit N]

Fetches the OpenLineage 2.0.2 spec from openlineage.io once at startup,
then walks every `lineage_edges` row, builds the RunEvent via the same
`openlineage_builder.build_run_event` used by the API, and validates it.

Exit code = number of invalid events (so you can wire it into CI:
`python -m scripts.validate_openlineage && echo OK`).
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request

from jsonschema import Draft202012Validator, RefResolver
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.lineage import LineageEdge
from app.repositories import lineage_repo
from app.services import openlineage_builder

OPENLINEAGE_SPEC_URL = "https://openlineage.io/spec/2-0-2/OpenLineage.json"


def _fetch(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=10) as resp:
        return json.loads(resp.read())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="Validate at most N edges (0 = all)")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    print(f"Fetching OpenLineage schema: {OPENLINEAGE_SPEC_URL}")
    try:
        schema = _fetch(OPENLINEAGE_SPEC_URL)
    except Exception as exc:
        print(f"Failed to fetch schema: {exc}", file=sys.stderr)
        return 2

    # The OpenLineage spec uses $ref into the same document — use a resolver
    # that knows how to resolve those references.
    resolver = RefResolver(base_uri=OPENLINEAGE_SPEC_URL, referrer=schema)
    # The RunEvent definition lives at #/$defs/RunEvent
    run_event_schema = schema["$defs"]["RunEvent"]
    validator = Draft202012Validator(run_event_schema, resolver=resolver)

    db: Session = SessionLocal()
    try:
        query = db.query(LineageEdge).order_by(LineageEdge.id)
        if args.limit:
            query = query.limit(args.limit)
        edges: list[LineageEdge] = query.all()

        if not edges:
            print("No lineage edges in DB.")
            return 0

        invalid = 0
        for edge in edges:
            event = openlineage_builder.build_run_event(db, lineage_repo.get_by_id(db, edge.id))
            errors = sorted(validator.iter_errors(event), key=lambda e: e.path)
            if errors:
                invalid += 1
                print(f"\n[X] Edge {edge.id} — {len(errors)} validation error(s):")
                for err in errors:
                    path = "$" + "".join(f"[{p!r}]" for p in err.absolute_path)
                    print(f"    {path}: {err.message}")
            else:
                has_col_lineage = "columnLineage" in event["outputs"][0]["facets"]
                has_sql = "sql" in event["run"]["facets"]
                tags = []
                if has_col_lineage:
                    tags.append("columnLineage")
                if has_sql:
                    tags.append("sql")
                tag_str = f" ({', '.join(tags)})" if tags else ""
                if args.verbose:
                    print(f"  [OK] Edge {edge.id} valid{tag_str}")

        print(f"\n{'=' * 60}")
        valid = len(edges) - invalid
        print(f"Result: {valid}/{len(edges)} events valid against OpenLineage 2.0.2")
        if invalid:
            print(f"        {invalid} invalid — see details above")
        return invalid
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
