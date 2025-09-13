from fastapi import FastAPI
from app.routers import employees, auth

app = FastAPI(
    title="Employee Assessment API",
    description="An API for managing employee data with FastAPI and MongoDB.",
    version="1.0.0",
)

app.include_router(auth.router, tags=["Authentication"], prefix="/auth")
app.include_router(employees.router, tags=["Employees"], prefix="/employees")

@app.get("/", tags=["Root"])
async def read_root():
    return {"message": "Welcome to the Employee Assessment API!"}
