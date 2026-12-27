
import json
from pathlib import Path
from database import get_connection

PROJECT_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = PROJECT_DIR / "dataset"


def load_json(filename):
    file_path = DATASET_DIR / filename

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def import_restaurants(cursor, restaurants):

    query = """
        INSERT INTO restaurants (
            id, name, city, cuisine, description,
            lat, lng, rating, open_hours, is_open, price_band
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            name = VALUES(name),
            city = VALUES(city),
            cuisine = VALUES(cuisine),
            description = VALUES(description),
            lat = VALUES(lat),
            lng = VALUES(lng),
            rating = VALUES(rating),
            open_hours = VALUES(open_hours),
            is_open = VALUES(is_open),
            price_band = VALUES(price_band)
    """

    for restaurant in restaurants:
        cursor.execute(query, (
            restaurant["id"],
            restaurant["name"],
            restaurant["city"],
            restaurant["cuisine"],
            restaurant["description"],
            restaurant["lat"],
            restaurant["lng"],
            restaurant["rating"],
            restaurant["open_hours"],
            restaurant["is_open"],
            restaurant["price_band"]
        ))

    print("Restaurants imported:", len(restaurants))


def import_dishes(cursor, dishes):

    query = """
        INSERT INTO dishes (
            id, restaurant_id, name, veg_type,
            jain_friendly, spice_level, allergens,
            price, prep_minutes, rating
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            restaurant_id = VALUES(restaurant_id),
            name = VALUES(name),
            veg_type = VALUES(veg_type),
            jain_friendly = VALUES(jain_friendly),
            spice_level = VALUES(spice_level),
            allergens = VALUES(allergens),
            price = VALUES(price),
            prep_minutes = VALUES(prep_minutes),
            rating = VALUES(rating)
    """

    for dish in dishes:
        cursor.execute(query, (
            dish["id"],
            dish["restaurant_id"],
            dish["name"],
            dish["veg_type"],
            dish["jain_friendly"],
            dish["spice_level"],
            json.dumps(dish["allergens"]),
            dish["price"],
            dish["prep_minutes"],
            dish["rating"]
        ))

    print("Dishes imported:", len(dishes))


def main():

    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            import_restaurants(cursor, restaurants)
            import_dishes(cursor, dishes)

        connection.commit()

        print("\nDataset imported successfully!")

    except Exception as error:
        connection.rollback()
        print("Import failed:", error)
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    main()
