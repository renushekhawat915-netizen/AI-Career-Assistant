from fastapi import APIRouter , UploadFile , File , HTTPException
from pypdf import PdfReader 
from app.services.ai_service import analyze_resume ,  build_career_profile
import re
from datetime import datetime
from docx import Document
from app.services.job_service import search_jobs 

router = APIRouter(
    prefix = "/resume",
    tags = ["Resume"]
)

def calculate_duration(duration : str | None):
    if not duration:
        return None
    match = re.fullmatch(
        r"([A-Za-z]+)\s*[-–]\s*([A-Za-z]+)\s+(\d{4})",
        duration.strip()
    )
    if not match:
        return None
    
    start_month, end_month , year =match.groups()
    
    try:
       start = datetime.strptime(start_month , "%B").month
       end = datetime.strptime(end_month , "%B").month
    except ValueError:
        return None
    
    return end - start+1


def validate_skills(skills: list[str], resume_text: str):
    verified_skills = []

    for skill in skills:
        pattern = rf"\b{re.escape(skill)}\b"

        if re.search(pattern, resume_text, re.IGNORECASE):
            verified_skills.append(skill)

    return verified_skills

def validate_education(education, resume_text):
    for item in education:

        if item.start_year:
            year = str(item.start_year)

            if not re.search(rf"\b{year}\b", resume_text):
                item.start_year = None

        if item.graduation_year:
            year = str(item.graduation_year)

            if not re.search(rf"\b{year}\b", resume_text):
                item.graduation_year = None

    return education

def validate_projects(projects, resume_text):
    verified_projects = []

    for project in projects:
        if re.search(
            re.escape(project.name),
            resume_text,
            re.IGNORECASE
        ):
            verified_projects.append(project)

    return verified_projects

def validate_experience(experience, resume_text):
    verified_experience = []

    for item in experience:

        if not re.search(
            re.escape(item.role),
            resume_text,
            re.IGNORECASE
        ):
            continue

        if item.company and not re.search(
            re.escape(item.company),
            resume_text,
            re.IGNORECASE
        ):
            item.company = None

        if item.duration and not re.search(
            re.escape(item.duration),
            resume_text,
            re.IGNORECASE
        ):
            item.duration = None

        verified_experience.append(item)

    return verified_experience


def validate_suitable_roles(suitable_roles, skills, projects, experience):
    if not skills and not projects and not experience:
        return []

    verified_roles = []

    for item in suitable_roles:
        if item.role and item.reason:
            verified_roles.append(item)

    return verified_roles

def generate_resume_improvements(
    skills, projects, experience, education
):
    improvements = []

    if not skills:
        improvements.append(
            "Add your relevant technical skills, if applicable."
        )

    if not projects:
        improvements.append(
            "Include academic or personal projects, if you have completed any."
        )

    if not experience:
        improvements.append(
            "Add internship or work experience, if applicable."
        )

    if education and not any(
        item.start_year or item.graduation_year
        for item in education
    ):
        improvements.append(
            "Include your education start and graduation years, if available."
        )

    return improvements

  

@router.post("/upload")
async def Upload_resume(file : UploadFile = File(...), city : str |None = None):
     file.file.seek(0 ,2)
     file_size = file.file.tell()
     if file_size > 10 * 1024 * 1024:
        raise HTTPException(
         status_code=413,
         detail="File size must not exceed 10 MB"
     )

     file.file.seek(0)
     if file.filename.lower().endswith(".pdf"):
        try:
         pdf = PdfReader(file.file)
        
         text = ""

         for page in pdf.pages:
             text += page.extract_text() or ""
        except Exception:
         raise HTTPException(
            status_code=400,
            detail="Invalid or corrupted PDF file"
         )     

       
     elif file.filename.lower().endswith(".docx"):
        try:
         doc = Document(file.file)

         text = ""

         for paragraph in doc.paragraphs:
             text += paragraph.text + "\n"
        
         for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    text += cell.text + "\n"

        except Exception as e:
         print("DOCX ERROR:", repr(e))
         raise HTTPException(
            status_code=400,
            detail="Invalid or corrupted DOCX file"
         )  

     elif file.filename.lower().endswith(".txt"):
         try:
            text = file.file.read().decode("utf-8-sig")

         except UnicodeDecodeError:
            raise HTTPException(
                status_code=400,
                detail="TXT file must use UTF-8 encoding"
            )      

     else:
         raise HTTPException(
            status_code=400,
            detail="Only PDF, DOCX, and TXT files are supported"
         )
                
     if not text.strip():
         raise HTTPException(
            status_code=400,
            detail="No readable text found in the uploaded resume"
         )
    
     prompt = f"""
     Analyze the resume and extract information accurately.

     Return a valid JSON object with exactly these seven fields:
     skills, education, projects, experience, suitable_roles,
     recommended_target_role, resume_improvements.

     1. SKILLS:
     - Extract technical skills explicitly mentioned in the resume.
     - Include programming languages, frameworks, databases,
       tools, authentication and AI technologies.
     - Never invent or assume skills.
     - Return [] if no skills are mentioned.

     2. EDUCATION:
     Return objects containing:
     - degree: string
     - start_year: integer or null
     - graduation_year: integer or null
     - CGPA: string or null

     Rules:
     - Extract both years from a year range.
     - Example: 2024-2027 means start_year=2024
       and graduation_year=2027.
     - Preserve the exact CGPA.
     - Do not guess missing information.

     3. PROJECTS:
     Return objects containing:
     - name: string
     - description: list of strings
     - technologies: list of strings

     Rules:
     - Extract every distinct project.
     - Keep all bullet points belonging to one project together.
     - Do not duplicate projects.
     - Do not treat internship or company work as a project.
     - Do not invent descriptions or technologies.
     - Return [] if no projects are mentioned.

     4. EXPERIENCE:
     Return objects containing:
     - role: exact job title
     - company: string or null
     - duration: exact date range or null
     - duration_months: always null

     Rules:
     - Preserve the exact job title.
     - Extract company names only from employment experience.
     - Preserve original employment dates.
     - Never calculate or guess employment duration.
     - Do not include academic projects as employment.
     - Return [] if no employment experience is mentioned.

     5. SUITABLE ROLES:
     Return objects containing:
     - role: job title
     - reason: explanation based on resume evidence
     - search_keywords: list of 2-3 relevant job titles

     Rules:
     - Recommend realistic entry-level roles.
     - Consider actual skills, projects, education and experience.
     - Recommend only roles supported by practical evidence.
     - Do not recommend Data Engineer based only on Python,
       SQL or PostgreSQL.
     - Recommend AI/GenAI roles only when relevant practical
       AI project work is demonstrated.
     - Do not use interests as proof of skills.
     - Never mention employment experience if none exists.
     - Every reason must be supported by the resume.
     - Generate 2-3 short, specific job-title search keywords
       for every suitable role.
     - Keywords must represent the same role, not unrelated jobs.
     - Example:
       Python Backend Developer:
       ["Python Developer", "Backend Developer"]
     - Do not include skills as search keywords.
     - Never return empty search_keywords when a suitable role
       is recommended.
     - Return [] if evidence is insufficient.

     6. RECOMMENDED TARGET ROLE:
     - Select only ONE best-matching role from suitable_roles.
     - Return its exact job title as a string.
     - Never select a role outside suitable_roles.
     - Return null if suitable_roles is empty.

     7. RESUME IMPROVEMENTS:
     - Return 3 to 5 separate, actionable suggestions.
     - Analyze the complete resume, even when all sections exist.
     - Consider project descriptions, technical depth,
       achievements, internship responsibilities, formatting
       and relevant links.
     - Suggestions must relate to the actual resume.
     - Never invent achievements, metrics or information.
     - Do not use placeholder metrics such as X% or Y%.
     - Suggest genuine measurable results only if available.
     - Return [] only when no meaningful improvements exist.

     GENERAL RULES:
     - Use only information explicitly supported by the resume.
     - Never invent skills, projects, companies, job titles,
       education details or achievements.
     - Use null for missing individual values.
     - Use [] for missing list fields.
     - Do not confuse institutions, companies, projects
       and job titles.
     - Extract all relevant sections.
     - If information is unclear, return null instead of guessing.
     - Return JSON only, without Markdown, code fences
       or explanations.

     RESUME TEXT:
     {text}
     """
    

     try:
        answer = analyze_resume(prompt)

     except RuntimeError as e:
       status_code = 504 if "timed out" in str(e).lower() else 502

       raise HTTPException(
        status_code=status_code,
        detail=str(e)
      ) from e
     answer.skills = validate_skills(answer.skills, text)
     answer.education = validate_education(answer.education, text)
     answer.projects = validate_projects(answer.projects, text)
     answer.experience = validate_experience(answer.experience, text)
     answer.suitable_roles = validate_suitable_roles(
        answer.suitable_roles,
        answer.skills,
        answer.projects,
        answer.experience
        )

     if answer.recommended_target_role not in [
     item.role for item in answer.suitable_roles
      ]:
       answer.recommended_target_role = None

     for experience in answer.experience:
        experience.duration_months = calculate_duration(
            experience.duration
        )

     try:
        answer.career_profile = build_career_profile(answer)

     except RuntimeError as e:
        status_code = 504 if "timed out" in str(e).lower() else 502

        raise HTTPException(
        status_code=status_code,
        detail=str(e)
    ) from e
    
     try:
            jobs = search_jobs(
            answer.skills,
            city,
            answer.career_profile
    )

     except RuntimeError as e:
            status_code = 504 if "timed out" in str(e).lower() else 502

            raise HTTPException(
                status_code=status_code,
                detail=str(e)
      ) from e
     
     except ValueError as e:
            raise HTTPException(
            status_code=502,
            detail=str(e)
      ) from e

     return {
        "analysis": answer,
        "jobs": jobs
    }
