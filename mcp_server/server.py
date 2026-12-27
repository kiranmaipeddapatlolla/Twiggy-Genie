import json
import hashlib
import secrets

from mcp.server.fastmcp import FastMCP
from backend.database import get_connection
from backend.allergens import is_allowed, parse_allergens


# ==========================================
# MCP SERVER CONFIGURATION
# ==========================================

mcp = FastMCP("Twiggy Genie MCP Server")

mcp.settings.host = "127.0.0.1"
mcp.settings.port = 8001


# ==========================================
# AUTHENTICATION
# ==========================================

def validate_access_token(access_token):
    if not access_token:
        return None

    token_hash = hashlib.sha256(
        access_token.strip().encode("utf-8")
    ).hexdigest()

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    u.id,
                    u.name,
                    u.email,
                    u.diet,
                    u.allergens,
                    u.city,
                    u.address,
                    u.default_budget
                FROM auth_tokens t
                JOIN users u ON t.user_id = u.id
                WHERE t.token_hash = %s
                AND t.expires_at > UTC_TIMESTAMP()
            """, (token_hash,))

            user = cursor.fetchone()

            if not user:
                return None

            if user["allergens"]:
                user["allergens"] = json.loads(user["allergens"])
            else:
                user["allergens"] = []

            return user

    finally:
        connection.close()


# ==========================================
# DIET AND ALLERGEN VALIDATION
# ==========================================

def check_dish_eligibility(user, dish):
    diet = (user.get("diet") or "veg").lower()
    veg_type = (dish.get("veg_type") or "").lower()

    if diet == "veg" and veg_type != "veg":
        return "This dish is not suitable for a vegetarian user."

    if diet == "jain":
        if veg_type != "veg" or not dish.get("jain_friendly"):
            return "This dish is not suitable for a Jain user."

    if diet == "eggetarian" and veg_type == "nonveg":
        return "Non-vegetarian dishes are not allowed for this user."

    if not is_allowed(dish, user.get("allergens")):
        return ("Dish lists one of your allergens, "
                "or its allergen data is missing.")

    return None

# ==========================================
# CART HELPERS
# ==========================================

def get_active_cart_id(cursor, user_id):
    cursor.execute("""
        SELECT id
        FROM carts
        WHERE user_id = %s AND status = 'ACTIVE'
        ORDER BY id DESC
        LIMIT 1
    """, (user_id,))

    cart = cursor.fetchone()
    return cart["id"] if cart else None


def get_or_create_active_cart(cursor, user_id):
    cart_id = get_active_cart_id(cursor, user_id)

    if cart_id:
        return cart_id

    cursor.execute("""
        INSERT INTO carts (user_id, status)
        VALUES (%s, 'ACTIVE')
    """, (user_id,))

    return cursor.lastrowid


def cancel_pending_confirmations(cursor, cart_id):
    cursor.execute("""
        UPDATE order_confirmations
        SET used = 1
        WHERE cart_id = %s AND used = 0
    """, (cart_id,))


# ==========================================
# ORDER HELPERS
# ==========================================

def order_fingerprint(items, address):
    lines = sorted(
        (
            str(item["dish_id"]),
            int(item["quantity"]),
            float(item["price"])
        )
        for item in items
    )

    data = json.dumps([lines, address])

    return hashlib.sha256(
        data.encode("utf-8")
    ).hexdigest()[:16]


def get_order_items(cursor, cart_id):
    cursor.execute("""
        SELECT d.name
        FROM cart_items ci
        JOIN dishes d ON ci.dish_id = d.id
        JOIN restaurants r ON d.restaurant_id = r.id
        WHERE ci.cart_id = %s AND r.is_open = FALSE
        LIMIT 1
    """, (cart_id,))

    closed_dish = cursor.fetchone()

    if closed_dish:
        raise ValueError(
            "Restaurant for "
            + closed_dish["name"]
            + " is currently closed."
        )

    cursor.execute("""
        SELECT
            d.id AS dish_id,
            d.name AS dish_name,
            d.price,
            SUM(ci.quantity) AS quantity,
            (d.price * SUM(ci.quantity)) AS line_total,
            d.veg_type,
            d.jain_friendly,
            d.allergens
        FROM cart_items ci
        JOIN dishes d ON ci.dish_id = d.id
        WHERE ci.cart_id = %s
        GROUP BY
            d.id, d.name, d.price,
            d.veg_type, d.jain_friendly, d.allergens
        ORDER BY d.name
    """, (cart_id,))

    items = cursor.fetchall()

    for item in items:
        # SUM() returns a Decimal, which json.dumps can't serialise
        item["quantity"] = int(item["quantity"])
        item["price"] = float(item["price"])
        item["line_total"] = float(item["line_total"])

        if isinstance(item["allergens"], str):
            try:
                item["allergens"] = json.loads(item["allergens"])
            except json.JSONDecodeError:
                item["allergens"] = [item["allergens"]]

    return items

def validate_cart_for_user(user, items):
    for item in items:
        problem = check_dish_eligibility(user, item)

        if problem:
            raise ValueError(
                item["dish_name"] + ": " + problem
            )


# ==========================================
# TOOL 1: SEARCH RESTAURANTS
# ==========================================

@mcp.tool()
def search_restaurants(city: str):
    """Find open restaurants in a city."""

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    id,
                    name,
                    city,
                    cuisine,
                    description,
                    rating,
                    open_hours,
                    is_open,
                    price_band
                FROM restaurants
                WHERE city = %s AND is_open = TRUE
                ORDER BY rating DESC
            """, (city,))

            restaurants = cursor.fetchall()

            return {
                "total": len(restaurants),
                "restaurants": restaurants
            }

    finally:
        connection.close()


# ==========================================
# TOOL 2: GET MENU
# ==========================================

@mcp.tool()
def get_menu(restaurant_id: str):
    """Get restaurant details and its menu."""

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT *
                FROM restaurants
                WHERE id = %s
            """, (restaurant_id,))

            restaurant = cursor.fetchone()

            if not restaurant:
                return {"error": "Restaurant not found"}

            cursor.execute("""
                SELECT *
                FROM dishes
                WHERE restaurant_id = %s
                ORDER BY rating DESC
            """, (restaurant_id,))

            dishes = cursor.fetchall()

            for dish in dishes:
                dish["price"] = float(dish["price"])

                if isinstance(dish["allergens"], str):
                    try:
                        dish["allergens"] = json.loads(
                            dish["allergens"]
                        )
                    except json.JSONDecodeError:
                        dish["allergens"] = [dish["allergens"]]

            return {
                "restaurant": restaurant,
                "total_dishes": len(dishes),
                "menu": dishes
            }

    finally:
        connection.close()


# ==========================================
# TOOL 3: SEARCH DISHES
# ==========================================

@mcp.tool()
def search_dishes(
    city: str,
    dish_name: str = None,
    veg_type: str = None,
    max_price: float = None,
    max_spice: int = None,
    exclude_allergens: list[str] = None,
    access_token: str = None,
    max_prep_minutes: int = None,
    cuisine: str = None,
    jain_friendly: bool = False,
    min_spice: int = None
):
    """
    Search dishes by city, dish name, veg type, price, spice,
    preparation time and excluded allergens. Returns up to 50
    matching dishes. prep_minutes is kitchen preparation time,
    not delivery time.
    """

    if not city or not city.strip():
        return {"error": "Please provide a city."}

    if veg_type and veg_type.lower() not in ["veg", "nonveg", "eggetarian"]:
        return {"error": "veg_type must be veg, nonveg or eggetarian."}

    if max_price is not None and max_price < 0:
        return {"error": "Maximum price cannot be negative."}

    if max_spice is not None and not 0 <= max_spice <= 5:
        return {"error": "Spice level must be between 0 and 5."}

    if min_spice is not None and not 0 <= min_spice <= 5:
        return {"error": "Spice level must be between 0 and 5."}

    if max_prep_minutes is not None and max_prep_minutes < 0:
        return {"error": "Preparation time cannot be negative."}

    excluded = list(exclude_allergens or [])
    user = None

    # A logged-in user's profile allergens and diet always apply
    if access_token:
        user = validate_access_token(access_token)
        if not user:
            return {"error": "Invalid or expired access token"}
        excluded += user["allergens"]

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            query = """
                SELECT d.id AS dish_id, d.restaurant_id,
                       d.name AS dish_name, d.veg_type, d.jain_friendly,
                       d.spice_level, d.allergens, d.price, d.prep_minutes,
                       d.rating, r.name AS restaurant_name, r.city, r.cuisine
                FROM dishes d
                INNER JOIN restaurants r ON d.restaurant_id = r.id
                WHERE LOWER(TRIM(r.city)) = LOWER(TRIM(%s))
                  AND r.is_open = TRUE
            """
            params = [city.strip()]

            if dish_name:
                query += " AND LOWER(d.name) LIKE %s"
                params.append("%" + dish_name.strip().lower() + "%")

            if veg_type:
                if veg_type.lower() == "eggetarian":
                    query += " AND LOWER(d.veg_type) IN ('veg', 'eggetarian')"
                else:
                    query += " AND LOWER(d.veg_type) = %s"
                    params.append(veg_type.lower())

            if max_price is not None:
                query += " AND d.price <= %s"
                params.append(max_price)

            if max_spice is not None:
                query += " AND d.spice_level <= %s"
                params.append(max_spice)

            if min_spice is not None:
                query += " AND d.spice_level >= %s"
                params.append(min_spice)

            if max_prep_minutes is not None:
                query += " AND d.prep_minutes <= %s"
                params.append(max_prep_minutes)

            if cuisine:
                query += " AND LOWER(r.cuisine) LIKE %s"
                params.append("%" + cuisine.strip().lower() + "%")

            if jain_friendly:
                query += " AND d.jain_friendly = 1"

            query += " ORDER BY d.rating DESC"

            cursor.execute(query, tuple(params))
            dishes = []

            # Filter first, then limit to 50
            for dish in cursor.fetchall():
                if not is_allowed(dish, excluded):
                    continue
                if user and check_dish_eligibility(user, dish):
                    continue

                dish["price"] = float(dish["price"])
                if dish.get("rating") is not None:
                    dish["rating"] = float(dish["rating"])
                dish["allergens"] = parse_allergens(dish.get("allergens"))
                dishes.append(dish)

                if len(dishes) == 50:
                    break

            return {
                "total": len(dishes),
                "excluded_allergens": excluded,
                "dishes": dishes
            }

    except Exception as e:
        return {"error": "Dish search failed: " + str(e)}

    finally:
        connection.close()

# ==========================================
# TOOL 3: ADD TO CART
# ==========================================

@mcp.tool()
def add_to_cart(
    access_token: str,
    dish_id: str,
    quantity: int = 1
):
    """Add an eligible dish to the user's cart."""

    if quantity < 1 or quantity > 50:
        return {"error": "Quantity must be between 1 and 50"}

    user = validate_access_token(access_token)

    if not user:
        return {"error": "Invalid or expired access token"}

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    d.*,
                    r.is_open,
                    r.name AS restaurant_name
                FROM dishes d
                JOIN restaurants r ON d.restaurant_id = r.id
                WHERE d.id = %s
            """, (dish_id,))

            dish = cursor.fetchone()

            if not dish:
                return {"error": "Dish not found"}

            if not dish["is_open"]:
                return {"error": "Restaurant is currently closed"}

            problem = check_dish_eligibility(user, dish)

            if problem:
                return {"error": problem}

            cart_id = get_or_create_active_cart(
                cursor, user["id"]
            )

            cursor.execute("""
                SELECT id, quantity
                FROM cart_items
                WHERE cart_id = %s AND dish_id = %s
            """, (cart_id, dish_id))

            existing_item = cursor.fetchone()

            if existing_item:
                new_quantity = (
                    existing_item["quantity"] + quantity
                )

                if new_quantity > 50:
                    return {
                        "error": "Maximum quantity allowed is 50"
                    }

                cursor.execute("""
                    UPDATE cart_items
                    SET quantity = %s
                    WHERE id = %s
                """, (
                    new_quantity,
                    existing_item["id"]
                ))

            else:
                cursor.execute("""
                    INSERT INTO cart_items
                    (cart_id, dish_id, quantity)
                    VALUES (%s, %s, %s)
                """, (cart_id, dish_id, quantity))

            cancel_pending_confirmations(cursor, cart_id)

        connection.commit()

        return {
            "message": "Dish added to cart successfully",
            "dish_id": dish_id,
            "dish_name": dish["name"],
            "quantity_added": quantity
        }

    except Exception as e:
        connection.rollback()
        return {"error": str(e)}

    finally:
        connection.close()


# ==========================================
# TOOL: UPDATE CART QUANTITY
# ==========================================

@mcp.tool()
def update_cart(
    access_token: str,
    dish_id: str,
    quantity: int
):
    """Set the exact quantity of an existing cart item."""

    if quantity < 1 or quantity > 50:
        return {"error": "Quantity must be between 1 and 50"}

    user = validate_access_token(access_token)

    if not user:
        return {"error": "Invalid or expired access token"}

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cart_id = get_active_cart_id(cursor, user["id"])

            if not cart_id:
                return {"error": "Your cart is empty"}

            cursor.execute("""
                SELECT id
                FROM cart_items
                WHERE cart_id = %s AND dish_id = %s
            """, (cart_id, dish_id))

            item = cursor.fetchone()

            if not item:
                return {"error": "Dish not found in your cart"}

            cursor.execute("""
                UPDATE cart_items
                SET quantity = %s
                WHERE id = %s
            """, (quantity, item["id"]))

            cancel_pending_confirmations(cursor, cart_id)

        connection.commit()

        return {
            "message": "Cart quantity updated successfully",
            "dish_id": dish_id,
            "quantity": quantity
        }

    except Exception as e:
        connection.rollback()
        return {"error": str(e)}

    finally:
        connection.close()

# ==========================================
# TOOL 4: VIEW CART
# ==========================================

@mcp.tool()
def view_cart(access_token: str):
    """View the authenticated user's active cart."""

    user = validate_access_token(access_token)

    if not user:
        return {"error": "Invalid or expired access token"}

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cart_id = get_active_cart_id(
                cursor, user["id"]
            )

            if not cart_id:
                return {
                    "message": "Your cart is empty",
                    "items": [],
                    "total_amount": 0
                }

            items = get_order_items(cursor, cart_id)

            total = round(
                sum(item["line_total"] for item in items), 2
            )

            return {
                "cart_id": cart_id,
                "items": items,
                "total_amount": total,
                "currency": "INR"
            }

    finally:
        connection.close()


# ==========================================
# TOOL 5: PREVIEW ORDER
# ==========================================

@mcp.tool()
def preview_order(access_token: str):
    """Create a 10-minute order preview. Does not place the order."""

    user = validate_access_token(access_token)

    if not user:
        return {"error": "Invalid or expired access token"}

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            address = user.get("address")

            if not address or not address.strip():
                return {
                    "error": "Please add a delivery address to your profile"
                }

            cart_id = get_active_cart_id(
                cursor, user["id"]
            )

            if not cart_id:
                return {"error": "Your cart is empty"}

            items = get_order_items(cursor, cart_id)

            if not items:
                return {"error": "Your cart is empty"}

            validate_cart_for_user(user, items)

            total = round(
                sum(item["line_total"] for item in items), 2
            )

            fingerprint = order_fingerprint(items, address)

            confirmation_id = (
                secrets.token_urlsafe(18)
                + "."
                + fingerprint
            )

            cursor.execute("""
                INSERT INTO order_confirmations
                (
                    confirmation_id,
                    user_id,
                    cart_id,
                    expires_at,
                    used
                )
                VALUES (
                    %s,
                    %s,
                    %s,
                    DATE_ADD(UTC_TIMESTAMP(), INTERVAL 10 MINUTE),
                    0
                )
            """, (
                confirmation_id,
                user["id"],
                cart_id
            ))

        connection.commit()

        return {
            "message": "Order preview created successfully",
            "items": items,
            "total_amount": total,
            "currency": "INR",
            "delivery_address": address,
            "confirmation_id": confirmation_id,
            "instruction": (
                "Show this order preview to the customer "
                "and wait for explicit confirmation."
            )
        }

    except Exception as e:
        connection.rollback()
        return {"error": str(e)}

    finally:
        connection.close()


# ==========================================
# TOOL 6: PLACE ORDER
# ==========================================

@mcp.tool()
def place_order(
    access_token: str,
    confirmation_id: str
):
    """Place an order using a valid, unused preview confirmation."""

    user = validate_access_token(access_token)

    if not user:
        return {"error": "Invalid or expired access token"}

    connection = get_connection()

    try:
        with connection.cursor() as cursor:

            address = user.get("address")

            if not address or not address.strip():
                return {"error": "Delivery address is missing"}

            cursor.execute("""
                SELECT
                    id,
                    cart_id,
                    used,
                    expires_at > UTC_TIMESTAMP() AS is_valid
                FROM order_confirmations
                WHERE confirmation_id = %s
                AND user_id = %s
                FOR UPDATE
            """, (
                confirmation_id,
                user["id"]
            ))

            confirmation = cursor.fetchone()

            if not confirmation:
                return {"error": "Invalid confirmation ID"}

            if confirmation["used"]:
                return {
                    "error": "Confirmation already used. Please preview again."
                }

            if not confirmation["is_valid"]:
                return {
                    "error": "Confirmation expired. Please preview again."
                }

            cart_id = confirmation["cart_id"]

            cursor.execute("""
                SELECT id
                FROM carts
                WHERE id = %s
                AND user_id = %s
                AND status = 'ACTIVE'
                FOR UPDATE
            """, (
                cart_id,
                user["id"]
            ))

            if not cursor.fetchone():
                return {
                    "error": "Cart is no longer active. Please preview again."
                }

            items = get_order_items(cursor, cart_id)

            if not items:
                return {"error": "Your cart is empty"}

            validate_cart_for_user(user, items)

            total = round(
                sum(item["line_total"] for item in items), 2
            )

            approved_fingerprint = (
                confirmation_id.rsplit(".", 1)[-1]
            )

            current_fingerprint = order_fingerprint(
                items, address
            )

            if approved_fingerprint != current_fingerprint:
                return {
                    "error": (
                        "Cart or address changed after preview. "
                        "Please preview your order again."
                    )
                }

            cursor.execute("""
                INSERT INTO orders
                (
                    user_id,
                    cart_id,
                    total_amount,
                    delivery_address,
                    status
                )
                VALUES (%s, %s, %s, %s, 'PLACED')
            """, (
                user["id"],
                cart_id,
                total,
                address
            ))

            order_id = cursor.lastrowid

            for item in items:
                cursor.execute("""
                    INSERT INTO order_items
                    (order_id, dish_id, quantity, price)
                    VALUES (%s, %s, %s, %s)
                """, (
                    order_id,
                    item["dish_id"],
                    item["quantity"],
                    item["price"]
                ))

            cursor.execute("""
                UPDATE order_confirmations
                SET used = 1
                WHERE id = %s
            """, (confirmation["id"],))

            cursor.execute("""
                UPDATE carts
                SET status = 'CHECKED_OUT'
                WHERE id = %s AND user_id = %s
            """, (
                cart_id,
                user["id"]
            ))

        connection.commit()

        return {
            "message": "Order placed successfully",
            "order_id": order_id,
            "status": "PLACED",
            "total_amount": total,
            "currency": "INR",
            "delivery_address": address,
            "items": items
        }

    except Exception as e:
        connection.rollback()
        return {"error": str(e)}

    finally:
        connection.close()


# ==========================================
# TOOL 7: TRACK ORDER
# ==========================================

@mcp.tool()
def track_order(
    access_token: str,
    order_id: int
):
    """Track an order belonging to the authenticated user."""

    user = validate_access_token(access_token)

    if not user:
        return {"error": "Invalid or expired access token"}

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    id AS order_id,
                    total_amount,
                    delivery_address,
                    status,
                    created_at
                FROM orders
                WHERE id = %s AND user_id = %s
            """, (
                order_id,
                user["id"]
            ))

            order = cursor.fetchone()

            if not order:
                return {"error": "Order not found"}

            cursor.execute("""
                SELECT
                    oi.dish_id,
                    d.name AS dish_name,
                    oi.quantity,
                    oi.price,
                    (oi.quantity * oi.price) AS line_total
                FROM order_items oi
                JOIN dishes d ON oi.dish_id = d.id
                WHERE oi.order_id = %s
            """, (order_id,))

            items = cursor.fetchall()

            order["total_amount"] = float(
                order["total_amount"]
            )

            if order["created_at"]:
                order["created_at"] = (
                    order["created_at"].isoformat()
                )

            for item in items:
                item["price"] = float(item["price"])
                item["line_total"] = float(item["line_total"])

            return {
                "message": "Order details retrieved successfully",
                "order": order,
                "items": items
            }

    finally:
        connection.close()


# ==========================================
# TOOL 8: CANCEL ORDER
# ==========================================

@mcp.tool()
def cancel_order(
    access_token: str,
    order_id: int
):
    """Cancel an order only while its status is PLACED or ACCEPTED."""

    user = validate_access_token(access_token)

    if not user:
        return {"error": "Invalid or expired access token"}

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, status
                FROM orders
                WHERE id = %s AND user_id = %s
                FOR UPDATE
            """, (
                order_id,
                user["id"]
            ))

            order = cursor.fetchone()

            if not order:
                return {"error": "Order not found"}

            old_status = order["status"]

            if old_status not in ("PLACED", "ACCEPTED"):
                return {
                    "error": (
                        "Order cannot be cancelled because it is "
                        + old_status
                    )
                }

            cursor.execute("""
                UPDATE orders
                SET status = 'CANCELLED'
                WHERE id = %s AND user_id = %s
            """, (
                order_id,
                user["id"]
            ))

        connection.commit()

        return {
            "message": "Order cancelled successfully",
            "order_id": order_id,
            "previous_status": old_status,
            "status": "CANCELLED"
        }

    except Exception as e:
        connection.rollback()
        return {"error": str(e)}

    finally:
        connection.close()


# ==========================================
# START MCP SERVER
# ==========================================

if __name__ == "__main__":
    mcp.run(transport="streamable-http")