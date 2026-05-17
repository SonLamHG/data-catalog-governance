"""Schemas for the stateless `suggest-metadata` endpoint.

Distinct from `enrichment`: enrichment operates on an existing Dataset row
(post-registration). `suggest` is fired BEFORE the dataset exists — the FE
sends the freshly-introspected schema and gets back a draft so the user
isn't typing dataset_name / tags / description from scratch.
"""
from pydantic import BaseModel, Field


class SuggestColumn(BaseModel):
    name: str
    data_type: str = ""
    nullable: bool = True
    description: str | None = None


class SuggestMetadataRequest(BaseModel):
    source_table: str = Field(..., description="schema.table or table — used as a naming hint")
    source_system: str | None = Field(
        default=None,
        description="Logical source (OMS, CRM, ...). Helps the LLM disambiguate column meanings.",
    )
    columns: list[SuggestColumn] = Field(..., min_length=1)
    sample_rows: list[dict] | None = Field(
        default=None,
        description="Optional small sample (≤10 rows). Improves business context inference.",
    )


class SuggestMetadataResponse(BaseModel):
    dataset_name: str
    description: str
    business_description: str
    tags: list[str]
    suggested_owner_team: str
    # `source` lets the FE label the suggestion ("AI" vs "fallback heuristic")
    # so the user knows whether to trust it more or less.
    source: str = Field(..., description="'llm' when OpenAI ran, 'fallback' for the heuristic path")
