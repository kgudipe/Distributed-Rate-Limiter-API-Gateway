from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class TenantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    contact_email: EmailStr


class TenantResponse(BaseModel):
    id: int
    name: str
    contact_email: str
    key_count: int = 0


class PolicyCreate(BaseModel):
    tenant_id: int
    name: str = Field(min_length=1, max_length=200)
    algorithm: str
    limit: int = Field(gt=0)
    window_seconds: int = Field(gt=0)
    burst: int = Field(gt=0)
    fail_open: bool = False


class PolicyUpdate(BaseModel):
    name: str | None = None
    algorithm: str | None = None
    limit: int | None = Field(default=None, gt=0)
    window_seconds: int | None = Field(default=None, gt=0)
    burst: int | None = Field(default=None, gt=0)
    fail_open: bool | None = None


class PolicyResponse(BaseModel):
    id: int
    tenant_id: int
    name: str
    algorithm: str
    limit: int
    window_seconds: int
    burst: int
    fail_open: bool


class RouteCreate(BaseModel):
    path_prefix: str = Field(pattern=r"^/")
    upstream_url: str
    strip_prefix: bool = True
    timeout_ms: int = Field(default=5000, gt=0)
    active: bool = True
    policy_id: int | None = None


class RouteResponse(BaseModel):
    id: int
    path_prefix: str
    upstream_url: str
    strip_prefix: bool
    timeout_ms: int
    active: bool


class ApiKeyCreate(BaseModel):
    default_policy_id: int


class ApiKeyCreateResponse(BaseModel):
    id: int
    raw_key: str
    key_prefix: str
