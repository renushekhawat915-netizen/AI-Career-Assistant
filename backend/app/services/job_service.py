import re
import requests
from concurrent.futures import ThreadPoolExecutor

from app.services.ai_service import check_job_relevance


URL = "https://mcp.youth4work.com/api/v1/public/tools/search_jobs"



def fetch_jobs(keyword, city=None):
    payload = {"query": keyword}

    if city:
        payload["city"] = city

    try:
        response = requests.post(
            URL,
            json=payload,
            timeout= (5 ,15)
        )

        response.raise_for_status()

        data = response.json()
        jobs = data.get("results", [])

        if jobs:
            print(jobs[0])

        return jobs

    except requests.exceptions.Timeout as e:
        raise RuntimeError("Job search API request timed out") from e

    except requests.exceptions.RequestException as e:
        raise RuntimeError("Job search API request failed") from e

def search_jobs_by_query(query, city=None):
    if not query or not query.strip():
        return {"results": [], "totalMatched": 0}

    jobs = fetch_jobs(query.strip(), city)

    return {
        "results": jobs,
        "totalMatched": len(jobs)
    }


def search_jobs(skills, city=None , career_profile=None):

    if not skills:
        return {
            "results": [],
            "totalMatched": 0
        }

    # Step 1: Create search tasks from candidate skills
    search_tasks = list(dict.fromkeys(
        skill.strip()
        for skill in skills
        if skill and skill.strip()
    ))

    # Step 2: Fetch jobs in parallel
    with ThreadPoolExecutor(max_workers=4) as executor:

        fetched_jobs = list(
            executor.map(
                lambda keyword: fetch_jobs(keyword, city),
                search_tasks
            )
        )

    # Step 3: Combine all fetched jobs
    all_fetched_jobs = []

    for jobs in fetched_jobs:
        all_fetched_jobs.extend(jobs)
    

    # Step 4: Remove duplicate jobs before AI evaluation
    unique_jobs = {}

    for job in all_fetched_jobs:

        job_id = (
            job.get("id")
            or job.get("url")
            or f"{job.get('title')}|{job.get('company')}"
        )

        if job_id not in unique_jobs:
            unique_jobs[job_id] = job

    jobs_to_check = list(unique_jobs.values())

    if not jobs_to_check:
        return {
            "results": [],
            "totalMatched": 0
        }

    # Step 5: Prepare job details for AI
    job_context = [
        {
            "title": job.get("title") or "",
            "skills": job.get("skills") or ""
        }
        for job in jobs_to_check
    ]

    # Step 6: AI checks career relevance
    relevance_results = check_job_relevance(
       career_profile,
        job_context
    )

    if len(relevance_results) != len(jobs_to_check):
        raise ValueError(
            "Job relevance result count does not match job count"
        )

    # Step 7: Keep only relevant jobs
    relevant_jobs = []

    for job, is_relevant in zip(
        jobs_to_check,
        relevance_results
    ):

        if not is_relevant:
            continue

        job["match_label"] = "Career Relevant"

        relevant_jobs.append(job)

    return {
        "results": relevant_jobs,
        "totalMatched": len(relevant_jobs)
    }
