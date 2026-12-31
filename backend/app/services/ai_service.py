import os
import json
import time
import requests
from dotenv import load_dotenv
from app.schemas.schema import ResumeAnalysis , CandidateCareerProfile

MODEL_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"


load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise RuntimeError("GEMINI_API_KEY environment variable not found")

api_key = api_key.strip()


def generate_gemini_response(prompt: str):
    max_attempts = 2

    for attempt in range(max_attempts):

        try:
            response = requests.post(
                MODEL_URL,
                headers={"x-goog-api-key": api_key},
                json={
                    "contents": [
                        {
                            "parts": [
                                {"text": prompt}
                            ]
                        }
                    ],
                    "generationConfig": {
                        "temperature": 0,
                        "responseMimeType": "application/json"
                    }
                },
                timeout=(10 , 20)
            )

            response.raise_for_status()

            data = response.json()

            candidates = data.get("candidates")

            if not candidates:
                raise ValueError("Gemini returned an empty response")

            parts = candidates[0].get("content", {}).get("parts", [])

            if not parts or not parts[0].get("text"):
                raise ValueError("Gemini response contains no text")

            return parts[0]["text"]

        except requests.exceptions.Timeout as e:

            if attempt == max_attempts - 1:
                raise RuntimeError("Gemini API request timed out") from e

            time.sleep(2)

        except requests.exceptions.RequestException as e:

            if isinstance(e, requests.exceptions.HTTPError):

                if e.response.status_code not in [429, 500, 502, 503, 504]:
                    raise RuntimeError("Gemini API request failed") from e

            if attempt == max_attempts - 1:
                raise RuntimeError("Gemini API request failed") from e

            time.sleep(2)


def analyze_resume(prompt: str):

    answer = generate_gemini_response(prompt).strip()

    # Convert JSON text into Python data
    data = json.loads(answer)

    # Validate data using Pydantic
    validated_data = ResumeAnalysis.model_validate(data)

    return validated_data


def build_career_profile(resume_data: ResumeAnalysis):

    prompt = f"""
    Analyze this candidate's professional background.

    Skills:
    {json.dumps(resume_data.skills)}

    Projects:
    {json.dumps([project.model_dump() for project in resume_data.projects])}

    Experience:
    {json.dumps([item.model_dump() for item in resume_data.experience])}

    Suitable roles:
    {json.dumps([role.model_dump() for role in resume_data.suitable_roles])}

    Identify the candidate's primary career domain
    and closely related domains.

    Focus on the candidate's actual professional direction,
    not just individual technical skills.

    Return JSON with exactly these fields:
    {{
        "primary_career_domain": "string",
        "related_domains": ["string"],
        "technical_skills": ["string"]
    }}
    """

    answer = generate_gemini_response(prompt).strip()
    
    data = json.loads(answer)
    
    if isinstance(data, list) and len(data) == 1:
      data = data[0]

    return CandidateCareerProfile.model_validate(data) 


def check_job_relevance(career_profile, jobs):

    prompt = f"""
    Candidate's career profile:
     {json.dumps(career_profile.model_dump())}

    Your task is to decide whether each job
    is related to the candidate's technical career field.

        Rules:

        1. The candidate's primary career domain is the most important factor when evaluating a job.
     
        2. Consider jobs from the primary career domain relevant when their actual role is technical 
        and related to the candidate's background.
       
       3. Include closely related technical domains such as
        backend development, API development, software
        engineering, AI and GenAI development, cloud
        engineering, DevOps, platform engineering, and
        infrastructure engineering.

        These domains are considered career-relevant even
        when they are not the candidate's primary career domain.
        
        4. Evaluate the available job title and required skills.
        Use the job title as the primary indicator of the role.
        Do not assume responsibilities that are not provided.
       
        5. A different programming language, framework or database does not make a job irrelevant if 
        its actual technical role belongs to the candidate's career domain or a closely related domain.
       
        6. Common skills such as Python, SQL, Git, REST APIs or Postman alone are not sufficient to
        establish relevance.
        
        7. Reject jobs when the job title clearly identifies an unrelated
        professional role, including Digital Marketing, Marketing
        Executive, Sales Executive, Business Development Executive,
        Data Entry Operator, or Technical Writer.
        Technical keywords in the skills list must never override
        an unrelated job title.

        8. Identify the actual professional domain and primary
        purpose of the job, not just its technical skills.

        If a job primarily belongs to a non-IT domain, such as
        agriculture, soil and water engineering, climate science,
        maritime studies, geoinformatics, or general surveys,
        return false when programming or machine learning is
        only used as a supporting tool.

        Technical keywords such as Python, SQL, AI, or machine
        learning must not make an otherwise unrelated job relevant.

        However, include research positions when their primary
        focus is software development, computer science, AI,
        machine learning, NLP, computer vision, or other
        related computing technologies.

        Evaluate what the job is fundamentally about, rather
        than simply matching keywords.
      
        9. Do not reject a job solely because of seniority, experience requirements or job level.
        Evaluate career-domain relevance independently of candidate eligibility.
      
        10. Leadership and management positions should be evaluated based on their actual responsibilities.
        A technical title or technical skill tags alone do not establish relevance.
     
        11. If the available job information is insufficient to establish a meaningful connection to 
        the candidate's technical career domain, return false.
      
        12. Return exactly one boolean for each job, preserving the original job order.

    Job details:
    {json.dumps(jobs)}

        Return a JSON object with exactly one key: "results".

        The "results" array MUST contain exactly {len(jobs)} boolean values.

        - Return exactly one boolean for every input job.
        - Do not add extra boolean values.
        - Do not skip any job.
        - Preserve the original job order.
        - Do not include explanations or additional fields.

        Expected format:
        {{
            "results": [true, false]
        }}
    """
    answer = generate_gemini_response(prompt).strip()
    data = json.loads(answer)


   # Normalize Gemini response
    if isinstance(data, list):
            if len(data) == 1 and isinstance(data[0], dict):
                data = data[0]
            elif all(isinstance(item, bool) for item in data):
                data = {"results": data}
            else:
                raise ValueError("Gemini returned an unexpected list format")

    if not isinstance(data, dict):
            raise ValueError("Invalid job relevance response format")

    results = data.get("results")

    if not isinstance(results, list):
            raise ValueError("Gemini did not return a results list")

    if len(results) != len(jobs):
            raise ValueError("Gemini result count does not match job count")

    if not all(isinstance(item, bool) for item in results):
            raise ValueError("Gemini returned non-boolean relevance values")

    return results