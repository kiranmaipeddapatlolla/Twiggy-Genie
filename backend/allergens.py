"""Shared allergen rules. Save as backend/allergens.py."""
import json
import re

# Word seen in text or database -> allergen group(s)
ALIASES = {
    "peanut": {"peanut"}, "groundnut": {"peanut"},
    "tree nut": {"tree nut"}, "cashew": {"tree nut"},
    "almond": {"tree nut"}, "walnut": {"tree nut"},
    "pistachio": {"tree nut"}, "nut": {"peanut", "tree nut"},
    "dairy": {"dairy"}, "milk": {"dairy"}, "lactose": {"dairy"},
    "paneer": {"dairy"}, "gluten": {"gluten"}, "wheat": {"gluten"},
    "egg": {"egg"}, "soy": {"soy"}, "soya": {"soy"},
    "fish": {"fish"}, "shellfish": {"shellfish"},
    "prawn": {"shellfish"}, "shrimp": {"shellfish"},
    "sesame": {"sesame"}, "mustard": {"mustard"},
    "butter": {"dairy"},
    "cheese": {"dairy"},
    "curd": {"dairy"},
    "yogurt": {"dairy"},
    "yoghurt": {"dairy"},
    "cream": {"dairy"},
     "ghee": {"dairy"},
}

WORD = re.compile(
    r"\b(" + "|".join(sorted(ALIASES, key=len, reverse=True)) + r")(?:e?s)?\b"
)


def groups(text):
    found = set()
    for word in WORD.findall(str(text).lower().replace("_", " ")):
        found |= ALIASES[word]
    return found


def parse_allergens(value):
    """Return a list, or None when allergen data is missing."""
    if value is None:
        return None
    if isinstance(value, str):
        if not value.strip():
            return None
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            value = value.split(",")
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list):
        return None
    return [str(item).strip().lower() for item in value if str(item).strip()]


def is_allowed(dish, excluded):
    """excluded: words such as ['peanuts']. Missing data is never safe."""
    if not excluded:
        return True

    listed = parse_allergens(dish.get("allergens"))
    if listed is None:
        return False

    wanted, exact = set(), set()
    for word in excluded:
        exact.add(str(word).strip().lower())
        wanted |= groups(word)

    name = dish.get("dish_name") or dish.get("name") or ""

    if exact.intersection(listed) or wanted & groups(name):
        return False

    return not any(wanted & groups(item) for item in listed)
