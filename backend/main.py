import json
import hashlib
import secrets
import re

from datetime import datetime, timedelta
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from pymysql.err import IntegrityError

from backend.database import get_connection


app = FastAPI(
    title="Twiggy Genie Commerce API",
    description="Food ordering backend for Twiggy Genie",
    version="1.0.0"
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Reads "Authorization: Bearer <token>" and adds the Authorize button in /docs
bearer_scheme = HTTPBearer(auto_error=False)

NEXT_STATUS = {
    "PLACED": "ACCEPTED",
    "ACCEPTED": "PREPARING",
    "PREPARING": "OUT_FOR_DELIVERY",
    "OUT_FOR_DELIVERY": "DELIVERED"
}

# Cancellation is allowed only before the kitchen starts cooking
CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}


# ===================================== MODELS

class RegisterUser(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=2, max_length=100)
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    default_budget: float = Field(default=500, gt=0)


class LoginUser(BaseModel):
    email: str
    password: str


class CartAddItem(BaseModel):
    dish_id: str = Field(min_length=1, max_length=10)
    quantity: int = Field(default=1, ge=1, le=50)


class CartUpdateItem(BaseModel):
    dish_id: str = Field(min_length=1, max_length=10)
    quantity: int = Field(ge=1, le=50)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=10, max_length=100)


# ===================================== PASSWORDS

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    password_hash = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt, n=16384, r=8, p=1, dklen=64
    )
    return "scrypt$16384$" + salt.hex() + "$" + password_hash.hex()


def verify_password(plain_password: str, stored_hash: str) -> bool:
    try:
        algorithm, n, salt_hex, hash_hex = stored_hash.split("$")

        if algorithm != "scrypt":
            return False

        expected_hash = bytes.fromhex(hash_hex)
        actual_hash = hashlib.scrypt(
            plain_password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n), r=8, p=1,
            dklen=len(expected_hash)
        )
        return secrets.compare_digest(actual_hash, expected_hash)

    except (ValueError, TypeError):
        return False


# ===================================== HOME

@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie Commerce API",
        "status": "Running"
    }


# ===================================== REGISTER AND LOGIN

@app.post("/api/register")
def register_user(user: RegisterUser):
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", user.email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address")

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT id FROM users WHERE email = %s", (user.email,))

            if cursor.fetchone():
                raise HTTPException(status_code=409, detail="Email is already registered")

            cursor.execute(
                """
                INSERT INTO users (
                    name, email, password_hash, diet, allergens,
                    city, address, latitude, longitude, default_budget
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    user.name, user.email, hash_password(user.password),
                    user.diet, json.dumps(user.allergens), user.city,
                    user.address, user.latitude, user.longitude,
                    user.default_budget
                )
            )
            user_id = cursor.lastrowid

        connection.commit()

        return {
            "message": "User registered successfully",
            "user_id": user_id,
            "name": user.name,
            "email": user.email
        }

    except IntegrityError:
        connection.rollback()
        raise HTTPException(status_code=409, detail="Email is already registered")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@app.post("/api/login")
def login_user(user: LoginUser):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM users WHERE email = %s", (user.email,))
            existing_user = cursor.fetchone()

            if not existing_user or not verify_password(
                user.password, existing_user["password_hash"]
            ):
                raise HTTPException(status_code=401, detail="Invalid email or password")

            # Only the hash of the token is stored
            token = secrets.token_urlsafe(32)
            token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
            expires_at = datetime.utcnow() + timedelta(days=7)

            cursor.execute(
                """
                INSERT INTO auth_tokens (user_id, token_hash, expires_at)
                VALUES (%s, %s, %s)
                """,
                (existing_user["id"], token_hash, expires_at)
            )

        connection.commit()

        return {
            "message": "Login successful",
            "user_id": existing_user["id"],
            "name": existing_user["name"],
            "token": token,
            "token_type": "Bearer",
            "expires_at": expires_at.isoformat()
        }

    except HTTPException:
        connection.rollback()
        raise

    except Exception:
        connection.rollback()
        raise HTTPException(status_code=500, detail="Login failed. Please try again.")

    finally:
        connection.close()


# ===================================== AUTHENTICATION

def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme)
):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authorization token is required")

    token = credentials.credentials.strip()

    if not token:
        raise HTTPException(status_code=401, detail="Token is empty")

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT u.id, u.name, u.email, u.diet, u.allergens,
                       u.city, u.address, u.default_budget
                FROM auth_tokens t
                JOIN users u ON t.user_id = u.id
                WHERE t.token_hash = %s
                AND t.expires_at > UTC_TIMESTAMP()
                """,
                (token_hash,)
            )
            current_user = cursor.fetchone()

            if not current_user:
                raise HTTPException(status_code=401, detail="Invalid or expired token")

            if current_user["allergens"]:
                current_user["allergens"] = json.loads(current_user["allergens"])
            else:
                current_user["allergens"] = []

            return current_user

    finally:
        connection.close()


@app.get("/api/me")
def get_my_profile(current_user: dict = Depends(get_current_user)):
    return {"message": "Authentication successful", "user": current_user}


# ===================================== RESTAURANTS AND DISHES

@app.get("/api/restaurants")
def search_restaurants(city: str, cuisine: Optional[str] = None):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            query = "SELECT * FROM restaurants WHERE city = %s AND is_open = TRUE"
            params = [city]

            if cuisine:
                query += " AND cuisine = %s"
                params.append(cuisine)

            cursor.execute(query, params)
            restaurants = cursor.fetchall()

            return {"total": len(restaurants), "restaurants": restaurants}

    finally:
        connection.close()


@app.get("/api/restaurants/{restaurant_id}/menu")
def get_menu(restaurant_id: str):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM restaurants WHERE id = %s", (restaurant_id,))
            restaurant = cursor.fetchone()

            if not restaurant:
                raise HTTPException(status_code=404, detail="Restaurant not found")

            cursor.execute(
                "SELECT * FROM dishes WHERE restaurant_id = %s ORDER BY rating DESC",
                (restaurant_id,)
            )
            dishes = cursor.fetchall()

            return {
                "restaurant": restaurant,
                "total_dishes": len(dishes),
                "menu": dishes
            }

    finally:
        connection.close()


@app.get("/api/dishes")
def search_dishes(
    city: str,
    veg_type: Optional[str] = None,
    max_price: Optional[float] = None,
    max_spice: Optional[int] = None
):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            query = """
                SELECT d.*, r.name AS restaurant_name, r.city
                FROM dishes d
                JOIN restaurants r ON d.restaurant_id = r.id
                WHERE r.city = %s
                AND r.is_open = TRUE
            """
            params = [city]

            if veg_type:
                query += " AND d.veg_type = %s"
                params.append(veg_type)

            if max_price is not None:
                query += " AND d.price <= %s"
                params.append(max_price)

            if max_spice is not None:
                query += " AND d.spice_level <= %s"
                params.append(max_spice)

            cursor.execute(query, params)
            dishes = cursor.fetchall()

            return {"total": len(dishes), "dishes": dishes}

    finally:
        connection.close()


# ===================================== CART HELPERS

def cancel_pending_confirmations(cursor, cart_id):
    # A changed cart must be previewed and approved again
    cursor.execute(
        "UPDATE order_confirmations SET used = 1 WHERE cart_id = %s AND used = 0",
        (cart_id,)
    )


def get_active_cart_id(cursor, user_id):
    cursor.execute(
        """
        SELECT id FROM carts
        WHERE user_id = %s AND status = 'ACTIVE'
        ORDER BY id DESC
        LIMIT 1
        """,
        (user_id,)
    )
    cart = cursor.fetchone()
    return cart["id"] if cart else None


def get_or_create_active_cart(cursor, user_id):
    cart_id = get_active_cart_id(cursor, user_id)

    if cart_id:
        return cart_id

    cursor.execute(
        "INSERT INTO carts (user_id, status) VALUES (%s, 'ACTIVE')",
        (user_id,)
    )
    return cursor.lastrowid


# ===================================== CART APIS

@app.post("/api/cart/add")
def add_to_cart(item: CartAddItem, current_user: dict = Depends(get_current_user)):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT d.id, d.name, d.price, r.is_open
                FROM dishes d
                JOIN restaurants r ON d.restaurant_id = r.id
                WHERE d.id = %s
                """,
                (item.dish_id,)
            )
            dish = cursor.fetchone()

            if not dish:
                raise HTTPException(status_code=404, detail="Dish not found")

            if not dish["is_open"]:
                raise HTTPException(status_code=400, detail="Restaurant is currently closed")

            cart_id = get_or_create_active_cart(cursor, current_user["id"])

            cursor.execute(
                "SELECT id, quantity FROM cart_items WHERE cart_id = %s AND dish_id = %s",
                (cart_id, item.dish_id)
            )
            existing_item = cursor.fetchone()

            if existing_item:
                new_quantity = existing_item["quantity"] + item.quantity

                if new_quantity > 50:
                    raise HTTPException(status_code=400, detail="Maximum quantity allowed is 50")

                cursor.execute(
                    "UPDATE cart_items SET quantity = %s WHERE id = %s",
                    (new_quantity, existing_item["id"])
                )
            else:
                cursor.execute(
                    "INSERT INTO cart_items (cart_id, dish_id, quantity) VALUES (%s, %s, %s)",
                    (cart_id, item.dish_id, item.quantity)
                )

            cancel_pending_confirmations(cursor, cart_id)

        connection.commit()

        return {
            "message": "Dish added to cart successfully",
            "dish_id": item.dish_id,
            "dish_name": dish["name"],
            "quantity_added": item.quantity
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@app.get("/api/cart")
def view_cart(current_user: dict = Depends(get_current_user)):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cart_id = get_active_cart_id(cursor, current_user["id"])

            if not cart_id:
                return {"message": "Your cart is empty", "items": [], "total_amount": 0}

            cursor.execute(
                """
                SELECT d.id AS dish_id, d.name AS dish_name, d.price,
                       ci.quantity, (d.price * ci.quantity) AS line_total
                FROM cart_items ci
                JOIN dishes d ON ci.dish_id = d.id
                WHERE ci.cart_id = %s
                """,
                (cart_id,)
            )
            items = cursor.fetchall()

            for item in items:
                item["price"] = float(item["price"])
                item["line_total"] = float(item["line_total"])

            total_amount = sum(item["line_total"] for item in items)

            return {
                "cart_id": cart_id,
                "items": items,
                "total_amount": round(total_amount, 2)
            }

    finally:
        connection.close()


@app.put("/api/cart/update")
def update_cart(item: CartUpdateItem, current_user: dict = Depends(get_current_user)):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cart_id = get_active_cart_id(cursor, current_user["id"])

            if not cart_id:
                raise HTTPException(status_code=404, detail="Cart not found")

            # MySQL reports 0 changed rows when the quantity is unchanged,
            # so check that the item exists first
            cursor.execute(
                "SELECT id FROM cart_items WHERE cart_id = %s AND dish_id = %s",
                (cart_id, item.dish_id)
            )
            existing_item = cursor.fetchone()

            if not existing_item:
                raise HTTPException(status_code=404, detail="Dish not found in your cart")

            cursor.execute(
                "UPDATE cart_items SET quantity = %s WHERE id = %s",
                (item.quantity, existing_item["id"])
            )
            cancel_pending_confirmations(cursor, cart_id)

        connection.commit()

        return {
            "message": "Cart quantity updated successfully",
            "dish_id": item.dish_id,
            "new_quantity": item.quantity
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@app.delete("/api/cart/remove/{dish_id}")
def remove_from_cart(dish_id: str, current_user: dict = Depends(get_current_user)):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cart_id = get_active_cart_id(cursor, current_user["id"])

            if not cart_id:
                raise HTTPException(status_code=404, detail="Cart not found")

            cursor.execute(
                "DELETE FROM cart_items WHERE cart_id = %s AND dish_id = %s",
                (cart_id, dish_id)
            )

            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="Dish not found in your cart")

            cancel_pending_confirmations(cursor, cart_id)

        connection.commit()

        return {"message": "Dish removed from cart successfully", "dish_id": dish_id}

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# ===================================== ORDER HELPERS

def get_cart_items_and_total(cursor, cart_id):
    cursor.execute(
        """
        SELECT d.name
        FROM cart_items ci
        JOIN dishes d ON ci.dish_id = d.id
        JOIN restaurants r ON d.restaurant_id = r.id
        WHERE ci.cart_id = %s AND r.is_open = FALSE
        LIMIT 1
        """,
        (cart_id,)
    )
    closed_dish = cursor.fetchone()

    if closed_dish:
        raise HTTPException(
            status_code=400,
            detail=f"The restaurant for {closed_dish['name']} is currently closed"
        )

    cursor.execute(
        """
        SELECT d.id AS dish_id, d.name AS dish_name, d.price,
               ci.quantity, (d.price * ci.quantity) AS line_total
        FROM cart_items ci
        JOIN dishes d ON ci.dish_id = d.id
        WHERE ci.cart_id = %s
        ORDER BY d.name
        """,
        (cart_id,)
    )
    items = cursor.fetchall()

    for item in items:
        item["price"] = float(item["price"])
        item["line_total"] = float(item["line_total"])

    total_amount = sum(item["line_total"] for item in items)

    return items, round(total_amount, 2)


def order_fingerprint(items, address):
    # Changes if any dish, quantity, price or the address changes
    lines = sorted((i["dish_id"], i["quantity"], i["price"]) for i in items)
    data = json.dumps([lines, address])
    return hashlib.sha256(data.encode("utf-8")).hexdigest()[:16]


def get_order_for_update(cursor, order_id, user_id):
    # FOR UPDATE stops a cancel and a status change running together
    cursor.execute(
        "SELECT id, status FROM orders WHERE id = %s AND user_id = %s FOR UPDATE",
        (order_id, user_id)
    )
    order = cursor.fetchone()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    return order


# ===================================== PREVIEW AND CONFIRM

@app.post("/api/orders/preview")
def preview_order(current_user: dict = Depends(get_current_user)):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            user_id = current_user["id"]
            delivery_address = current_user.get("address")

            if not delivery_address or not delivery_address.strip():
                raise HTTPException(
                    status_code=400,
                    detail="Please add a delivery address to your profile before placing an order"
                )

            cart_id = get_active_cart_id(cursor, user_id)

            if not cart_id:
                raise HTTPException(status_code=400, detail="Your cart is empty")

            items, total_amount = get_cart_items_and_total(cursor, cart_id)

            if not items:
                raise HTTPException(status_code=400, detail="Your cart is empty")

            # Random part plus fingerprint of what the user is shown.
            # Valid for 10 minutes.
            confirmation_id = (
                secrets.token_urlsafe(18) + "."
                + order_fingerprint(items, delivery_address)
            )
            expires_at = datetime.utcnow() + timedelta(minutes=10)

            cursor.execute(
                """
                INSERT INTO order_confirmations (
                    confirmation_id, user_id, cart_id, expires_at, used
                )
                VALUES (%s, %s, %s, %s, 0)
                """,
                (confirmation_id, user_id, cart_id, expires_at)
            )

        connection.commit()

        return {
            "message": "Order preview created. Please review and confirm your order.",
            "confirmation_id": confirmation_id,
            "expires_at_utc": expires_at.isoformat(),
            "cart_id": cart_id,
            "delivery_address": delivery_address,
            "items": items,
            "total_amount": total_amount,
            "currency": "INR",
            "next_step": "Send this confirmation_id to POST /api/orders/confirm only after the user agrees."
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@app.post("/api/orders/confirm")
def confirm_order(
    request: PlaceOrderRequest,
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            user_id = current_user["id"]
            delivery_address = current_user.get("address")

            if not delivery_address or not delivery_address.strip():
                raise HTTPException(
                    status_code=400,
                    detail="Please add a delivery address to your profile"
                )

            # Lock the row so it cannot be used twice at the same time
            cursor.execute(
                """
                SELECT id, cart_id, used,
                       expires_at > UTC_TIMESTAMP() AS is_valid
                FROM order_confirmations
                WHERE confirmation_id = %s AND user_id = %s
                FOR UPDATE
                """,
                (request.confirmation_id, user_id)
            )
            confirmation = cursor.fetchone()

            if not confirmation:
                raise HTTPException(status_code=400, detail="Invalid confirmation ID")

            if confirmation["used"]:
                raise HTTPException(
                    status_code=400,
                    detail="Confirmation is no longer valid. Please preview your order again."
                )

            if not confirmation["is_valid"]:
                raise HTTPException(
                    status_code=400,
                    detail="Confirmation ID has expired. Please preview your order again."
                )

            cart_id = confirmation["cart_id"]

            cursor.execute(
                """
                SELECT id FROM carts
                WHERE id = %s AND user_id = %s AND status = 'ACTIVE'
                FOR UPDATE
                """,
                (cart_id, user_id)
            )

            if not cursor.fetchone():
                raise HTTPException(
                    status_code=400,
                    detail="This cart is no longer active. Please create a new order preview."
                )

            items, total_amount = get_cart_items_and_total(cursor, cart_id)

            if not items:
                raise HTTPException(status_code=400, detail="Your cart is empty")

            approved = request.confirmation_id.rsplit(".", 1)[-1]

            if approved != order_fingerprint(items, delivery_address):
                raise HTTPException(
                    status_code=409,
                    detail="Prices, cart or address changed since the preview. Please preview your order again."
                )

            cursor.execute(
                """
                INSERT INTO orders (
                    user_id, cart_id, total_amount, delivery_address, status
                )
                VALUES (%s, %s, %s, %s, 'PLACED')
                """,
                (user_id, cart_id, total_amount, delivery_address)
            )
            order_id = cursor.lastrowid

            for item in items:
                cursor.execute(
                    """
                    INSERT INTO order_items (order_id, dish_id, quantity, price)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (order_id, item["dish_id"], item["quantity"], item["price"])
                )

            cursor.execute(
                "UPDATE order_confirmations SET used = 1 WHERE id = %s",
                (confirmation["id"],)
            )
            cursor.execute(
                "UPDATE carts SET status = 'CHECKED_OUT' WHERE id = %s AND user_id = %s",
                (cart_id, user_id)
            )

        connection.commit()

        return {
            "message": "Order placed successfully",
            "order_id": order_id,
            "status": "PLACED",
            "total_amount": total_amount,
            "currency": "INR",
            "delivery_address": delivery_address,
            "items": items
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# ===================================== HISTORY AND TRACKING

@app.get("/api/orders")
def get_order_history(current_user: dict = Depends(get_current_user)):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id AS order_id, total_amount, delivery_address,
                       status, created_at
                FROM orders
                WHERE user_id = %s
                ORDER BY created_at DESC
                """,
                (current_user["id"],)
            )
            orders = cursor.fetchall()

            for order in orders:
                order["total_amount"] = float(order["total_amount"])
                if order["created_at"]:
                    order["created_at"] = order["created_at"].isoformat()

            return {"total_orders": len(orders), "orders": orders}

    finally:
        connection.close()


@app.get("/api/orders/{order_id}")
def track_order(order_id: int, current_user: dict = Depends(get_current_user)):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id AS order_id, total_amount, delivery_address,
                       status, created_at
                FROM orders
                WHERE id = %s AND user_id = %s
                """,
                (order_id, current_user["id"])
            )
            order = cursor.fetchone()

            if not order:
                raise HTTPException(status_code=404, detail="Order not found")

            cursor.execute(
                """
                SELECT oi.dish_id, d.name AS dish_name, oi.quantity, oi.price,
                       (oi.quantity * oi.price) AS line_total
                FROM order_items oi
                JOIN dishes d ON oi.dish_id = d.id
                WHERE oi.order_id = %s
                """,
                (order_id,)
            )
            items = cursor.fetchall()

            order["total_amount"] = float(order["total_amount"])
            if order["created_at"]:
                order["created_at"] = order["created_at"].isoformat()

            for item in items:
                item["price"] = float(item["price"])
                item["line_total"] = float(item["line_total"])

            return {"order": order, "items": items}

    finally:
        connection.close()


# ===================================== STATUS SIMULATOR AND CANCEL

@app.post("/api/orders/{order_id}/simulate-status")
def simulate_order_status(
    order_id: int,
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            order = get_order_for_update(cursor, order_id, current_user["id"])
            old_status = order["status"]
            new_status = NEXT_STATUS.get(old_status)

            if not new_status:
                raise HTTPException(
                    status_code=400,
                    detail=f"Order is {old_status} and cannot move further"
                )

            cursor.execute(
                "UPDATE orders SET status = %s WHERE id = %s",
                (new_status, order_id)
            )

        connection.commit()

        return {
            "message": "Order status updated",
            "order_id": order_id,
            "previous_status": old_status,
            "status": new_status
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@app.post("/api/orders/{order_id}/cancel")
def cancel_order(order_id: int, current_user: dict = Depends(get_current_user)):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            order = get_order_for_update(cursor, order_id, current_user["id"])
            old_status = order["status"]

            if old_status not in CANCELLABLE_STATUSES:
                raise HTTPException(
                    status_code=400,
                    detail=f"Order cannot be cancelled because it is {old_status}"
                )

            cursor.execute(
                "UPDATE orders SET status = 'CANCELLED' WHERE id = %s",
                (order_id,)
            )

        connection.commit()

        return {
            "message": "Order cancelled successfully",
            "order_id": order_id,
            "previous_status": old_status,
            "status": "CANCELLED"
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()