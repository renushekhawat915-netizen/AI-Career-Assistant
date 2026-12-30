from fastapi import APIRouter
from app.services.job_service import search_jobs

router = APIRouter(
    prefix="/jobs",
    tags=["Jobs"]
)

@router.get("/search")
def search_job(
    query: str,
    skills: list[str],
    city: str | None = None
):
    result = search_jobs(skills, city)
    return result
