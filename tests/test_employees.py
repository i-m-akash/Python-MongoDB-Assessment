import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
import os
from dotenv import load_dotenv

from app.main import app
from app.db.database import get_employee_collection

# Load environment variables
load_dotenv()
MONGO_URI_TEST = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
TEST_DB_NAME = "assessment_db_test"

@pytest.fixture(scope="module")
def db_connection():
    """Yield a new database connection for the test module."""
    client = MongoClient(MONGO_URI_TEST)
    db = client[TEST_DB_NAME]
    yield db
    client.close()

@pytest.fixture(scope="module")
def employee_collection(db_connection):
    """Yields the employee collection and cleans it up after tests."""
    collection = db_connection["employees"]
    # Ensure the collection is clean before tests
    collection.delete_many({})
    # Re-create index for safety
    collection.create_index("employee_id", unique=True)
    yield collection
    # Clean up after all tests in the module are done
    collection.delete_many({})

@pytest.fixture(scope="module")
def client_fixture(employee_collection):
    """Yield a TestClient with the test database dependency overridden."""
    def override_get_employee_collection():
        return employee_collection

    app.dependency_overrides[get_employee_collection] = override_get_employee_collection

    with TestClient(app) as client:
        yield client

    # Clear overrides after tests
    app.dependency_overrides.clear()


@pytest.fixture(scope="module")
def auth_token(client_fixture):
    """Fixture to get a valid JWT token."""
    response = client_fixture.post(
        "/auth/token",
        data={"username": "testuser", "password": "testpassword"}
    )
    assert response.status_code == 200, "Failed to get auth token"
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


class TestEmployeeCRUD:
    @pytest.fixture(autouse=True)
    def setup_method(self, employee_collection):
        """Clean the collection before each test in this class."""
        employee_collection.delete_many({})

    def test_create_employee(self, client_fixture, auth_token):
        response = client_fixture.post(
            "/employees/",
            json={
                "employee_id": "E001",
                "name": "Test Employee 1",
                "department": "Testing",
                "salary": 50000,
                "joining_date": "2024-01-01",
                "skills": ["pytest", "fastapi"]
            },
            headers=auth_token
        )
        assert response.status_code == 201
        data = response.json()
        assert data["employee_id"] == "E001"
        assert data["name"] == "Test Employee 1"

    def test_create_employee_duplicate_id(self, client_fixture, auth_token):
        # First, create an employee
        client_fixture.post("/employees/", json={"employee_id": "E002", "name": "First", "department": "A", "salary": 1, "joining_date": "2024-01-01", "skills": []}, headers=auth_token)
        # Then, try to create another with the same ID
        response = client_fixture.post(
            "/employees/",
            json={"employee_id": "E002", "name": "Second", "department": "B", "salary": 2, "joining_date": "2024-01-02", "skills": []},
            headers=auth_token
        )
        assert response.status_code == 409

    def test_get_employee(self, client_fixture, auth_token):
        client_fixture.post("/employees/", json={"employee_id": "E003", "name": "Getter", "department": "A", "salary": 1, "joining_date": "2024-01-01", "skills": []}, headers=auth_token)
        response = client_fixture.get("/employees/E003")
        assert response.status_code == 200
        data = response.json()
        assert data["employee_id"] == "E003"

    def test_get_nonexistent_employee(self, client_fixture):
        response = client_fixture.get("/employees/E999")
        assert response.status_code == 404

    def test_update_employee(self, client_fixture, auth_token):
        client_fixture.post("/employees/", json={"employee_id": "E004", "name": "Updater", "department": "A", "salary": 1, "joining_date": "2024-01-01", "skills": []}, headers=auth_token)
        response = client_fixture.put(
            "/employees/E004",
            json={"salary": 55000},
            headers=auth_token
        )
        assert response.status_code == 200
        data = response.json()
        assert data["salary"] == 55000

    def test_delete_employee(self, client_fixture, auth_token):
        client_fixture.post("/employees/", json={"employee_id": "E005", "name": "Deleter", "department": "A", "salary": 1, "joining_date": "2024-01-01", "skills": []}, headers=auth_token)
        response = client_fixture.delete("/employees/E005", headers=auth_token)
        assert response.status_code == 200
        # Verify it's gone
        get_response = client_fixture.get("/employees/E005")
        assert get_response.status_code == 404


class TestEmployeeQuerying:
    @pytest.fixture(scope="class", autouse=True)
    def setup_class_data(self, client_fixture, auth_token, employee_collection):
        """Setup data for the entire TestEmployeeQuerying class."""
        employee_collection.delete_many({})
        employees_data = [
            {"employee_id": "E101", "name": "Alice", "department": "HR", "salary": 60000, "joining_date": "2023-01-10", "skills": ["communication", "recruiting"]},
            {"employee_id": "E102", "name": "Bob", "department": "Engineering", "salary": 80000, "joining_date": "2022-05-20", "skills": ["Python", "APIs"]},
            {"employee_id": "E103", "name": "Charlie", "department": "Engineering", "salary": 90000, "joining_date": "2023-08-15", "skills": ["Python", "MongoDB"]},
        ]
        for emp in employees_data:
            client_fixture.post("/employees/", json=emp, headers=auth_token)
        yield
        employee_collection.delete_many({})

    def test_list_employees_by_department(self, client_fixture):
        response = client_fixture.get("/employees/?department=Engineering")
        assert response.status_code == 200
        data = response.json()
        assert data["total_count"] == 2
        assert len(data["employees"]) == 2
        assert data["employees"][0]["employee_id"] == "E103"  # Newest first
        assert data["employees"][1]["employee_id"] == "E102"

    def test_search_by_skill(self, client_fixture):
        response = client_fixture.get("/employees/search?skill=Python")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        employee_ids = {emp["employee_id"] for emp in data}
        assert "E102" in employee_ids
        assert "E103" in employee_ids

    def test_avg_salary(self, client_fixture):
        response = client_fixture.get("/employees/avg-salary")
        assert response.status_code == 200
        data = response.json()
        depts = {item['department']: item['avg_salary'] for item in data}
        assert depts["HR"] == 60000
        assert depts["Engineering"] == 85000


class TestAuthentication:
    def test_unauthorized_create(self, client_fixture):
        response = client_fixture.post(
            "/employees/",
            json={"employee_id": "E900", "name": "Unauthorized", "department": "None", "salary": 10, "joining_date": "2024-01-01", "skills": []}
        )
        assert response.status_code == 401
