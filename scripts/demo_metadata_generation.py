import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services.metadata_service import MetadataExtractor, generate_metadata


def main() -> None:
    crm_payload = [
        {
            "customer_id": 1,
            "name": "Nguyen Van A",
            "city": "Ha Noi",
            "signup_date": "2026-01-03",
            "segment": "retail",
        },
        {
            "customer_id": 2,
            "name": "Tran Thi B",
            "city": "Da Nang",
            "signup_date": "2026-01-09",
            "segment": "enterprise",
        },
    ]

    billing_csv = """invoice_id,customer_id,amount,currency,invoice_date
INV-001,1,1200000,VND,2026-02-01
INV-002,2,4500000,VND,2026-02-03
"""

    support_payload = {
        "records": [
            {
                "ticket_id": "T-001",
                "customer_id": 1,
                "topic": "delivery delay",
                "priority": "high",
            },
            {
                "ticket_id": "T-002",
                "customer_id": 2,
                "topic": "payment issue",
                "priority": "medium",
            },
        ]
    }

    sources = [
        MetadataExtractor.build_source(
            source_name="crm_api",
            source_type="api",
            payload=crm_payload,
            uri="https://api.example.com/crm/customers",
            owner="Customer Ops Team",
            license="Internal Use",
            update_frequency="daily",
        ),
        MetadataExtractor.build_source(
            source_name="billing_csv",
            source_type="file",
            payload=billing_csv,
            uri="s3://data-lake/raw/billing_2026_02.csv",
            owner="Finance Team",
            license="Internal Use",
            update_frequency="daily",
        ),
        MetadataExtractor.build_source(
            source_name="support_system",
            source_type="db",
            payload=support_payload,
            uri="postgresql://support/tickets",
            owner="Support Team",
            license="Internal Restricted",
            update_frequency="hourly",
        ),
    ]

    metadata = generate_metadata(
        dataset_name="customer_360_dataset",
        sources=sources,
        enable_llm_enrichment=True,
    )

    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
