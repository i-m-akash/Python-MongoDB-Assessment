import os
from pymongo import MongoClient, errors
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Get MongoDB connection details from environment variables
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME = os.getenv("DB_NAME", "assessment_db")

class Database:
    def __init__(self):
        """
        Initializes the database connection and creates a unique index.
        """
        try:
            self.client = MongoClient(MONGO_URI)
            # Ping the server to check the connection
            self.client.admin.command('ping')
            print("Pinged your deployment. You successfully connected to MongoDB!")
        except errors.ConnectionFailure as e:
            print(f"Could not connect to MongoDB: {e}")
            # Handle connection error appropriately
            # For example, exit the application or raise an exception
            raise

        self.db = self.client[DB_NAME]

    def get_collection(self, collection_name: str):
        """
        Gets a collection from the database.
        """
        return self.db[collection_name]

    def close_connection(self):
        """
        Closes the MongoDB connection.
        """
        self.client.close()

# Create a single instance of the Database class
db_instance = Database()

def get_employee_collection():
    """
    Provides the employee collection instance and ensures the unique index exists.
    """
    employee_collection = db_instance.get_collection("employees")
    try:
        # Create a unique index on 'employee_id'
        employee_collection.create_index("employee_id", unique=True)
        print("Unique index on 'employee_id' created successfully.")
    except errors.OperationFailure as e:
        # This can happen if the index already exists
        if "already exists" in str(e):
            print("Index on 'employee_id' already exists.")
        else:
            # Handle other potential errors during index creation
            print(f"An error occurred during index creation: {e}")
            raise
    return employee_collection

# Example of how to get the collection
# This is not necessary here but shows how it would be used in other parts of the app
# employees_collection = get_employee_collection()
