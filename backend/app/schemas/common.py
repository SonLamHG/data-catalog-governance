from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class OwnerTeam(BaseModel):
    id: int
    name: str
    type: str
    department: str | None = None

    model_config = {"from_attributes": True}
