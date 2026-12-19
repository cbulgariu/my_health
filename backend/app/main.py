from fastapi import Depends, FastAPI

from app.deps import check_origin
from app.routers import assistant, auth, documents, search, treatments

app = FastAPI(title="MyHealth API", dependencies=[Depends(check_origin)])
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(treatments.router)
app.include_router(search.router)
app.include_router(assistant.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
