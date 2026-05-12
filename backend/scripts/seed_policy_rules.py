"""Seed initial policy rules into the database."""
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.models.policy_rule import PolicyRule

INITIAL_RULES = [
    {
        "name": "missing_owner_for_sensitive",
        "label": "Missing Owner for Sensitive Data",
        "enabled": True,
        "severity": "high",
    },
    {
        "name": "unclassified_sensitivity",
        "label": "Unclassified Active Dataset",
        "enabled": True,
        "severity": "medium",
    },
    {
        "name": "restricted_pending_review",
        "label": "Restricted Dataset Pending Review",
        "enabled": True,
        "severity": "high",
    },
    {
        "name": "stale_metadata",
        "label": "Stale Metadata (90+ days)",
        "enabled": True,
        "severity": "low",
    },
    {
        "name": "missing_lineage_high_readiness",
        "label": "Missing Lineage for High Readiness",
        "enabled": True,
        "severity": "medium",
    },
    {
        "name": "missing_description_for_sensitive",
        "label": "Missing Description for Sensitive Data",
        "enabled": True,
        "severity": "low",
    },
]


def main():
    db: Session = SessionLocal()
    try:
        for rule_config in INITIAL_RULES:
            existing = db.query(PolicyRule).filter(PolicyRule.name == rule_config["name"]).first()
            if not existing:
                rule = PolicyRule(**rule_config)
                db.add(rule)
                print(f"Added rule: {rule_config['name']}")
            else:
                print(f"Rule already exists: {rule_config['name']}")
        db.commit()
        print("✓ Policy rules seeded successfully")
    except Exception as e:
        db.rollback()
        print(f"✗ Error seeding rules: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
