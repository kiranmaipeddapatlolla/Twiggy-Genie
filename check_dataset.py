
import json
import os

DATASET_PATH = "dataset"

files = [
    "restaurants.json",
    "dishes.json",
    "intents.json"
]

print("\n===== TWIGGY GENIE DATASET CHECK =====\n")

for filename in files:
    path = os.path.join(DATASET_PATH, filename)

    if not os.path.exists(path):
        print(f"Missing file: {filename}")
        continue

    with open(path, "r", encoding="utf-8") as file:
        data = json.load(file)

    print(f"{filename}: {len(data)} records")

print("\n===== DATASET DETAILS =====\n")

with open("dataset/restaurants.json", encoding="utf-8") as f:
    restaurants = json.load(f)

with open("dataset/dishes.json", encoding="utf-8") as f:
    dishes = json.load(f)

with open("dataset/intents.json", encoding="utf-8") as f:
    intents = json.load(f)

print("Total restaurants:", len(restaurants))
print("Total dishes:", len(dishes))
print("Total sample intents:", len(intents))

print("\nFirst restaurant:")
print(restaurants[0])

print("\nFirst dish:")
print(dishes[0])

print("\nFirst sample intent:")
print(intents[0])

print("\nDataset verification completed!")
