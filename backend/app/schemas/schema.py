from pydantic import BaseModel , Field , field_validator

class Experience(BaseModel):
    role : str
    company : str | None = None
    duration: str | None = None
    duration_months : int | None = None

class Education(BaseModel):
    degree: str
    start_year: int | None = None
    graduation_year: int | None = None
    CGPA: str | None = None

class Project(BaseModel):
    name: str
    description: list[str]
    technologies: list[str] = Field(default_factory=list)

    @field_validator("description", mode="before")
    @classmethod
    def convert_description(cls, value):
        if isinstance(value, str):
            return [item.strip() for item in value.split(",")]
        return value

class JobRecommendation(BaseModel):
    role: str
    reason: str
    search_keywords: list[str] = Field(default_factory=list)

class CandidateCareerProfile(BaseModel):
    primary_career_domain: str
    related_domains: list[str]
    technical_skills: list[str]

class ResumeAnalysis(BaseModel):
    skills: list[str]
    education: list[Education]
    projects: list[Project]
    experience: list[Experience]
    suitable_roles: list[JobRecommendation]
    recommended_target_role : str |None = None
    career_profile: CandidateCareerProfile | None = None
    resume_improvements: list[str]

    @field_validator("resume_improvements", mode="before")
    @classmethod
    def convert_improvements(cls, value):
        if isinstance(value, str):
            return [value]
        return value