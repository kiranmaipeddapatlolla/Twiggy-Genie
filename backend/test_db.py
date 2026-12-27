
from database import get_connection

try:
    connection = get_connection()

    print("Successfully connected to Twiggy Genie database!")

    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE() AS db_name")
        result = cursor.fetchone()

        print("Connected database:", result["db_name"])

        cursor.execute("SHOW TABLES")
        tables = cursor.fetchall()

        print("\nAvailable tables:")

        for table in tables:
            print(list(table.values())[0])

    connection.close()

except Exception as error:
    print("Database connection failed!")
    print("Error:", error)
