from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    access_requests,
    admin_users,
    ai,
    api_keys,
    audit,
    auth,
    connections,
    dashboard,
    datasets,
    dpia,
    lineage,
    readiness,
    readiness_v2,
    readiness_v2_compliance,
    readiness_v2_governance,
    readiness_v2_ml,
    scan_jobs,
    search,
    violations,
)
from app.api.routes.admin import policy_rules as admin_policy_rules
from app.core.config import settings

app = FastAPI(
    title="AI20K-153 Data Catalog API",
    description="AI-powered data governance and catalog platform",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

origins = [o.strip() for o in settings.ALLOWED_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

prefix = settings.API_PREFIX
app.include_router(auth.router, prefix=prefix)
app.include_router(access_requests.router, prefix=prefix)
app.include_router(api_keys.router, prefix=prefix)
app.include_router(datasets.router, prefix=prefix)
app.include_router(connections.router, prefix=prefix)
app.include_router(connections.dataset_router, prefix=prefix)
app.include_router(search.router, prefix=prefix)
app.include_router(ai.router, prefix=prefix)
app.include_router(readiness.router, prefix=prefix)
app.include_router(readiness_v2.router, prefix=prefix)
app.include_router(readiness_v2_governance.router, prefix=prefix)
app.include_router(readiness_v2_compliance.router, prefix=prefix)
app.include_router(readiness_v2_ml.router, prefix=prefix)
app.include_router(dpia.router, prefix=prefix)
app.include_router(dashboard.router, prefix=prefix)
app.include_router(violations.router, prefix=prefix)
app.include_router(admin_policy_rules.router, prefix=prefix)
app.include_router(lineage.router, prefix=prefix)
app.include_router(audit.router, prefix=prefix)
app.include_router(admin_users.router, prefix=prefix)
app.include_router(scan_jobs.router, prefix=prefix)


@app.get("/health")
def health():
    return {"status": "ok"}
