from fastapi import APIRouter, Body, HTTPException, status, Depends, Query
from pymongo import errors, ASCENDING, DESCENDING, ReturnDocument
from pymongo.collection import Collection
from typing import List, Optional
from datetime import date, datetime

from ..db.database import get_employee_collection
from ..models.employee import (
    EmployeeModel,
    UpdateEmployeeModel,
    PaginatedEmployeeResponse,
    AvgSalaryResult,
)
from ..auth.jwt import get_current_active_user
from ..auth.jwt import User


router = APIRouter()


@router.get(
    "/",
    response_description="List all employees",
    response_model=PaginatedEmployeeResponse,
    response_model_by_alias=False,
)
def list_employees(
    department: Optional[str] = Query(None, description="Filter by department"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=100, description="Page size"),
    collection: Collection = Depends(get_employee_collection),
):
    """
    List employees with pagination, filtering by department, and sorting by joining_date.
    """
    query = {}
    if department:
        query["department"] = department

    total_count = collection.count_documents(query)
    skip = (page - 1) * page_size
    cursor = collection.find(query).sort("joining_date", DESCENDING).skip(skip).limit(page_size)

    employees = list(cursor)

    return {
        "total_count": total_count,
        "page": page,
        "page_size": page_size,
        "employees": employees,
    }


@router.get(
    "/avg-salary",
    response_description="Average salary by department",
    response_model=List[AvgSalaryResult],
)
def get_avg_salary_by_department(
    collection: Collection = Depends(get_employee_collection),
):
    """
    Use MongoDB aggregation to compute average salary grouped by department.
    """
    pipeline = [
        {"$group": {"_id": "$department", "avg_salary": {"$avg": "$salary"}}},
        {"$project": {"department": "$_id", "avg_salary": 1, "_id": 0}},
    ]
    results = list(collection.aggregate(pipeline))
    return results


@router.get(
    "/search",
    response_description="Search employees by skill",
    response_model=List[EmployeeModel],
    response_model_by_alias=False,
)
def search_employees_by_skill(
    skill: str = Query(..., description="Skill to search for"),
    collection: Collection = Depends(get_employee_collection),
):
    """
    Return employees who have the given skill in their skills array.
    """
    employees = list(collection.find({"skills": skill}))
    if not employees:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No employees found with the skill '{skill}'",
        )
    return employees


@router.post(
    "/",
    response_description="Add new employee",
    response_model=EmployeeModel,
    status_code=status.HTTP_201_CREATED,
    response_model_by_alias=False,
)
def create_employee(
    employee: EmployeeModel = Body(...),
    collection: Collection = Depends(get_employee_collection),
    current_user: User = Depends(get_current_active_user),
):
    """
    Insert a new employee record.
    A unique `employee_id` must be provided.
    """
    try:
        employee_dict = employee.model_dump(by_alias=True, exclude=["id"])

        # Convert date to datetime
        if isinstance(employee_dict.get("joining_date"), date):
            employee_dict["joining_date"] = datetime.combine(
                employee_dict["joining_date"], datetime.min.time()
            )

        result = collection.insert_one(employee_dict)
        created_employee = collection.find_one({"_id": result.inserted_id})
        return created_employee
    except errors.DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Employee with ID '{employee.employee_id}' already exists.",
        )


@router.get(
    "/{employee_id}",
    response_description="Get a single employee",
    response_model=EmployeeModel,
    response_model_by_alias=False,
)
def show_employee(
    employee_id: str, collection: Collection = Depends(get_employee_collection)
):
    """
    Get a single employee by `employee_id`.
    """
    employee = collection.find_one({"employee_id": employee_id})
    if employee:
        return employee

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Employee with ID {employee_id} not found",
    )


@router.put(
    "/{employee_id}",
    response_description="Update an employee",
    response_model=EmployeeModel,
    response_model_by_alias=False,
)
def update_employee(
    employee_id: str,
    employee: UpdateEmployeeModel = Body(...),
    collection: Collection = Depends(get_employee_collection),
    current_user: User = Depends(get_current_active_user),
):
    """
    Update an employee's details. Allows partial updates.
    """
    update_data = employee.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No update data provided",
        )

    # Convert date to datetime if present
    if "joining_date" in update_data and isinstance(update_data["joining_date"], date):
        update_data["joining_date"] = datetime.combine(
            update_data["joining_date"], datetime.min.time()
        )

    updated_employee = collection.find_one_and_update(
        {"employee_id": employee_id},
        {"$set": update_data},
        return_document=ReturnDocument.AFTER,
    )

    if updated_employee:
        return updated_employee

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Employee with ID {employee_id} not found",
    )


@router.delete("/{employee_id}", response_description="Delete an employee")
def delete_employee(
    employee_id: str,
    collection: Collection = Depends(get_employee_collection),
    current_user: User = Depends(get_current_active_user),
):
    """
    Delete an employee by `employee_id`.
    """
    delete_result = collection.delete_one({"employee_id": employee_id})

    if delete_result.deleted_count == 1:
        return {"status": "success", "message": "Employee deleted successfully."}

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Employee with ID {employee_id} not found",
    )
