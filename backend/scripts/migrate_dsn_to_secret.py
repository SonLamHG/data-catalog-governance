"""One-shot backfill: encrypt legacy plaintext DSNs into the secret store.

Usage (dry-run first):
    python -m scripts.migrate_dsn_to_secret --dry-run
    python -m scripts.migrate_dsn_to_secret --apply
    python -m scripts.migrate_dsn_to_secret --apply --clear-plaintext

What it does:
  - Walks every `dataset_source_connections` row.
  - For each row that has `dsn` but no `dsn_ref`: calls `secret_store.put_secret`
    on the active backend, writes the resulting ref into `dsn_ref`.
  - With `--clear-plaintext`: also nulls out `dsn`. Run this once you're
    confident reads work in production.

Idempotent — re-running on already-migrated rows is a no-op.

Active backend is whatever `SECRET_STORE_BACKEND` env points at. Run with
`SECRET_STORE_BACKEND=fernet FERNET_KEY=... python -m scripts.migrate_dsn_to_secret --apply`
to encrypt existing rows under fernet.
"""
from __future__ import annotations

import argparse
import sys

from app.core import secrets as secret_store
from app.core.database import SessionLocal
from app.models.dataset_source import DatasetSourceConnection


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply", action="store_true", help="Actually write changes (default: dry-run)"
    )
    parser.add_argument(
        "--clear-plaintext",
        action="store_true",
        help="After successful encryption, set dsn=NULL. Run only after verifying reads.",
    )
    parser.add_argument("--dry-run", action="store_true", help="No-op (default behaviour)")
    args = parser.parse_args()

    apply = args.apply and not args.dry_run

    db = SessionLocal()
    try:
        rows = db.query(DatasetSourceConnection).all()
        if not rows:
            print("No connections found.")
            return 0

        active = secret_store.get_active_store()
        print(f"Active secret store backend: {active.prefix.rstrip(':')}")
        print(f"Mode: {'APPLY' if apply else 'dry-run'}")
        print(f"Found {len(rows)} connection rows")
        print("-" * 60)

        n_already = n_migrated = n_cleared = n_skipped = 0
        for row in rows:
            label = f"#{row.id} (dataset_id={row.dataset_id}, table={row.source_table})"
            if row.dsn_ref:
                print(f"  [skip-already-migrated] {label}")
                n_already += 1
                if args.clear_plaintext and row.dsn:
                    if apply:
                        row.dsn = None
                    print(f"    → clearing legacy dsn")
                    n_cleared += 1
                continue
            if not row.dsn:
                print(f"  [skip-no-source] {label}: no dsn or dsn_ref")
                n_skipped += 1
                continue
            new_ref = active.put(row.dsn)
            if apply:
                row.dsn_ref = new_ref
                if args.clear_plaintext:
                    row.dsn = None
            print(f"  [migrated] {label} → {new_ref[:30]}...")
            n_migrated += 1
            if args.clear_plaintext:
                n_cleared += 1

        if apply:
            db.commit()

        print("-" * 60)
        print(f"Summary: migrated={n_migrated}, already-migrated={n_already}, "
              f"skipped={n_skipped}, plaintext-cleared={n_cleared}")
        if not apply:
            print("(Dry-run; pass --apply to write.)")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
