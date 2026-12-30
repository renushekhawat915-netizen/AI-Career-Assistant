from fastapi import FastAPI
from app.routes.resume import router as resume_route
from app.routes.job import router as job_route

app = FastAPI(
    title = "AI Career_Assistant",
    description ="An AI powered resume analyser and career guidence Appliation",
    version = "1.0.0"
)

app.include_router(resume_route)
app.include_router(job_route)

@app.get("/")
def home():
    return{
        "message" : "Welcome to my Application ",
        "status" : "Application is Running"
    }

