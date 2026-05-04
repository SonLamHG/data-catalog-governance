from pydantic import BaseModel

VALID_ROLES = {"admin", "data_steward", "dqo", "auditor", "viewer"}


class AdminUserItem(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    avatar_url: str | None
    last_login: str | None
    auth_providers: list[str]
    created_at: str


class AdminUserListResponse(BaseModel):
    items: list[AdminUserItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class AdminUserUpdateRequest(BaseModel):
    role: str | None = None
    is_active: bool | None = None
