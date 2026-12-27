import asyncio
import copy
import hashlib
import json
import re
import traceback
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from pydantic import BaseModel

from backend.allergens import groups, is_allowed


# ==========================================
# FASTAPI CONFIGURATION
# ==========================================

app = FastAPI(
    title="Twiggy Genie AI Agent",
    description="Connects local Llama 3.2 with Twiggy Genie MCP tools.",
    version="1.3.0"
)


# ==========================================
# SERVER CONFIGURATION
# ==========================================

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MCP_URL = "http://127.0.0.1:8001/mcp"

MODEL = "llama3.2"

# Local models can be slow: allow up to 5 minutes of silence
OLLAMA_TIMEOUT = httpx.Timeout(connect=10.0, read=300.0, write=30.0, pool=10.0)

# Keep the model loaded between messages
KEEP_ALIVE = "30m"


# ==========================================
# PROTECTED MCP TOOLS
# ==========================================

PROTECTED_TOOLS = {
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}

CONFIRMED_TOOLS = {"place_order", "cancel_order"}

# The assistant must ask these exact phrases before the action is allowed
PLACE_PHRASE = "confirm this order"
CANCEL_PHRASE = "confirm cancellation"

CITY_QUESTION = "Which city should I search in?"


# ==========================================
# REQUEST MODEL
# ==========================================

class ChatRequest(BaseModel):
    messages: list[dict[str, Any]]
    accessToken: str | None = None


# ==========================================
# AI SYSTEM PROMPT
# ==========================================

SYSTEM_PROMPT = """
You are Twiggy Genie, an intelligent food ordering assistant.

You help users discover restaurants, search dishes,
manage their food cart and place food orders.

STRICT RULES:

1. Use MCP tools when the user requests food searches or food ordering actions.
   Do not use MCP tools for greetings, thanks, or general conversation.
   Answer greetings and general conversation naturally.

2. Never invent restaurant names, dish names, prices, ratings,
   availability or order details.

3. Only provide information returned by MCP tools.

FOOD PREFERENCE MAPPING:

4. vegetarian or veg -> veg_type = "veg"
   non-vegetarian or nonveg -> veg_type = "nonveg"
   eggetarian -> veg_type = "eggetarian"

5. Never ask the user to choose veg when they have
   already said vegetarian.

SEARCH FILTERS:

6. If the user specifies a city, pass it to the MCP tool.

7. If the user specifies a maximum price, pass it as max_price.

8. If the user specifies a maximum spice level, pass it as max_spice.

9. Leave out filters the user did not mention. In a follow-up
   search, keep earlier filters unless the user changes them.

10. Do not ask unnecessary questions.

TOOL RESULTS:

11. Read the complete MCP tool result carefully.

12. Present actual dish names, prices, ratings and
    restaurant names from the tool output.

13. If no matching dishes are returned, clearly say so.

14. Never respond with programming code when the user
    asks to find food.

ORDERING:

15. Use cart tools to manage the user's cart.

16. Always use preview_order before placing an order.
    Show the preview, then ask exactly:
    "Do you confirm this order?"

17. Never place an order until the user answers yes.

18. Before cancelling, ask exactly:
    "Do you confirm cancellation of order <order id>?"

19. Never claim an order was placed or cancelled
    unless the corresponding MCP tool succeeds.

RESPONSE STYLE:

20. Be friendly and explain results in simple language.

21. Show food results as a readable list.

22. Include prices and restaurant names whenever available.
"""


# ==========================================
# CONVERT MCP TOOLS TO OLLAMA FORMAT
# ==========================================

def convert_mcp_tools(mcp_tools):

    ollama_tools = []

    for tool in mcp_tools:

        # Hide access_token from the model; the server adds it itself
        parameters = copy.deepcopy(tool.inputSchema)
        parameters.get("properties", {}).pop("access_token", None)

        if "required" in parameters:
            parameters["required"] = [
                name for name in parameters["required"]
                if name != "access_token"
            ]

        ollama_tools.append({
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": parameters
            }
        })

    return ollama_tools


# ==========================================
# CLEAN TOOL ARGUMENTS
# ==========================================

def clean_arguments(arguments):

    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return {}

    if not isinstance(arguments, dict):
        return {}

    # Small models often send empty values for optional filters
    return {
        key: value
        for key, value in arguments.items()
        if value not in (None, "", "null", "None")
        and key != "access_token"
    }


# ==========================================
# EXTRACT MCP TOOL RESULT
# ==========================================

def get_tool_result(result):

    if getattr(result, "structuredContent", None) is not None:

        return json.dumps(
            result.structuredContent,
            ensure_ascii=False,
            default=str
        )

    parts = [
        item.text
        for item in getattr(result, "content", [])
        if hasattr(item, "text")
    ]

    return "\n".join(parts) or "The MCP tool returned no information."


# ==========================================
# SHOW SEARCH RESULTS WITHOUT THE AI
# ==========================================

# Food requests must be answered from the database.
# Cart and order messages are left to the model.
# veg, vegetarian and common misspellings such as vegeterian or vegitarian
VEG_WORD = r"veg(?:[aei]?t[ae]?rian)?"

FOOD_QUERY = re.compile(
    r"^(?!.*\b(?:cancel|track)\b).*"
    r"\b(?:food|foods|dish|dishes|restaurants?|biryani|pizza|dosa|idli|"
    r"burger|meals?|jain|" + VEG_WORD + r"|non" + VEG_WORD +
    r"|eggetarian|cuisine)\b",
    re.IGNORECASE | re.DOTALL
)

# Simple greetings and thanks must not trigger food searches
GREETING_QUERY = re.compile(
    r"^(?:hi|hello|hey|hii|hiii|good morning|good afternoon|"
    r"good evening|how are you|how are you doing|thanks|thank you)"
    r"[!,.?\s]*$",
    re.IGNORECASE
)


def parse_output(text):

    # MCP may send one JSON value, or several one after another
    decoder = json.JSONDecoder()
    values, position, text = [], 0, text.strip()

    while position < len(text):
        value, position = decoder.raw_decode(text, position)
        values.append(value)

        while position < len(text) and text[position].isspace():
            position += 1

    return values[0] if len(values) == 1 else values


def find_records(data):

    if isinstance(data, str):
        try:
            return find_records(parse_output(data))
        except json.JSONDecodeError:
            return None

    if isinstance(data, list):
        return data if all(isinstance(x, dict) for x in data) else None

    if isinstance(data, dict):

        for key in ("result", "results", "dishes", "restaurants", "items", "menu", "data"):
            if key in data:
                return find_records(data[key])

        if "name" in data or "dish_name" in data:
            return [data]

    return None


def format_results(tool_output, limits, is_dishes):

    records = find_records(tool_output)

    # Never show unchecked output when the user has an allergy
    if records is None and limits["allergens"]:
        return "I couldn't check these results for allergens."

    # search_dishes returns at most 50, so there may be more matches
    capped = is_dishes and records is not None and len(records) >= 50

    if records is not None and is_dishes:
        records = [r for r in records if passes(r, limits)]

    # Unknown format: show the real output rather than guess
    if records is None:
        return "Database result:\n" + tool_output

    if not records:
        if is_dishes and "dish" in limits:
            if capped:
                return (
                    f"I found no {limits['dish']} in the first 50 results, "
                    "but there may be more in the database."
                )
            return f"No matching {limits['dish']} was found."
        return "No matching results were found in the database."

    total_count = len(records)
    prefix = "at least " if capped else ""
    lines = [f"Found {prefix}{total_count} matching result(s):", ""]

    # Limit dishes only; restaurant lists stay complete
    if is_dishes and total_count > 10:
        lines += ["Showing the top 10 results:", ""]
        records = records[:10]

    for number, record in enumerate(records, 1):

        title_key = next(
            (k for k in ("dish_name", "name", "restaurant_name") if k in record),
            None
        )
        title = record[title_key] if title_key else "Result"
        lines.append(f"{number}. {title}")

        for key, value in record.items():

            if key == title_key or value in (None, ""):
                continue

            label = key.replace("_", " ")

            if "price" in key.lower():
                value = f"₹{value}"

            if key == "prep_minutes":
                label = "preparation time (minutes, excludes delivery)"

            lines.append(f"   - {label}: {value}")

    if is_dishes and limits["allergens"]:
        lines.append(
            "\nThese don't list: " + ", ".join(sorted(limits["allergens"]))
            + ". Confirm with the restaurant, including cross-contamination."
        )

    return "\n".join(lines)


# ==========================================
# READ THE USER'S LIMITS FROM THEIR OWN WORDS
# ==========================================

AVOID = re.compile(
    r"(?:\bno|\bwithout|\ballergic to|\ballergy to|\bavoid|\bexclude)\b"
    r"([^.?!;]*)|([a-z ]+?)[ -](?:free|allergy)\b"
)
PRICE = re.compile(
    r"(?:under|below|within|less than|max(?:imum)?)\s*"
    r"(?:₹|rs\.?|inr)\s*(\d+)|(?:under|below)\s+(\d+)\b(?!\s*min)"
)
AT_LEAST = r"(?P<before>\b(?:at least|min(?:imum)?(?: of)?)\s+)?"
OR_MORE = (
    r"(?P<after>\s*(?:\+|(?:or|and)\s+(?:higher|above|more|up)\b"
    r"|plus\b|minimum\b))?"
)
# "spice level 4", "spice level 4 or higher", "spice of at least 4"
SPICE = re.compile(
    AT_LEAST + r"\bspic(?:e|y|iness)(?:\s*level)?"
    r"(?P<between>\D{0,20}?)(?P<level>[0-5])\b" + OR_MORE
)
# "4 or higher spice level", "at least 4 spice"
SPICE_FIRST = re.compile(
    AT_LEAST + r"\b(?P<level>[0-5])" + OR_MORE + r"\s*spic(?:e|y|iness)"
)
# "spice above 3" means 4 or more; "no more than 3" does not
OVER = re.compile(r"(?<!no )(?<!not )\b(?:above|over|more than|greater than)\b")


def read_spice(text):
    """Return (match, filter name, level), or None."""

    match = SPICE.search(text)

    if not match:
        match = SPICE_FIRST.search(text)
        # A bare "4 spicy dishes" is not a spice level
        if not match or not (match["before"] or match["after"]):
            return None

    level = int(match["level"])
    words = match.groupdict().get("between") or ""

    if OVER.search(words):
        return match, "min_spice", level + 1

    minimum = (
        match["before"] or match["after"]
        or re.search(r"at least|\bmin(?:imum)?\b", words)
    )

    return match, "min_spice" if minimum else "max_spice", level
DELIVERY = re.compile(r"deliver")

# Match these to SELECT DISTINCT city / cuisine FROM restaurants;
CITIES = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru",
    "hyderabad": "Hyderabad", "chennai": "Chennai",
    "mumbai": "Mumbai", "delhi": "Delhi", "pune": "Pune",
    "kolkata": "Kolkata",
}
CUISINES = ("south indian", "north indian", "chinese", "italian")

CITY = re.compile(r"\b(" + "|".join(CITIES) + r")\b")
CUISINE = re.compile(r"\b(" + "|".join(CUISINES) + r"|any cuisine)\b")

# "preparation time under 20 minutes", "ready in 20 minutes"
PREP = re.compile(
    r"\b(?:prep(?:aration)?(?:\s*time)?|ready|cook(?:ing)?\s*time)\b"
    r"(?P<words>[^\d₹,.;?!]{0,25}?)(?P<minutes>\d+)"
    r"(?:\s*min(?:ute)?s?\b)?(?P<tail>\s*or (?:less|under))?"
)
# "under 20 minutes preparation time"
PREP_AFTER = re.compile(
    r"(?P<words>under|below|less than|within|up to|at most|max(?:imum)?)\s*"
    r"(?P<minutes>\d+)\s*min(?:ute)?s?\s*(?:of\s+)?(?:prep|cook)\w*"
    r"(?:\s*time)?(?P<tail>)"
)


# Dish types the user can ask for by name
DISH = re.compile(
    r"(?<!no )(?<!not )(?<!without )\b(pizza|biryani|dosa|idli|burger|noodle|"
    r"pasta|khichdi|chaat|sandwich|momo|vada|samosa|paratha|thali|paneer|"
    r"fried rice)(?:es|s)?\b"
)
ANY_DISH = re.compile(r"\b(?:any(?:thing| dish| food)|all dishes)\b")

# Possible names of the keyword parameter in the search_dishes tool
KEYWORD_PARAMS = ("query", "keyword", "dish_name", "name", "search")


def read_constraints(messages):

    found = {"allergens": set(), "unknown_allergy": False}

    # Oldest first, so a newer price or preference wins
    for message in messages:

        if message["role"] != "user":
            continue

        text = str(message["content"]).lower()

        for after, before in AVOID.findall(text):
            found["allergens"] |= groups(after or before)

        if "allerg" in text and not groups(text):
            found["unknown_allergy"] = True

        prep = PREP.search(text) or PREP_AFTER.search(text)
        if prep:
            strict = re.search(r"under|below|less than|<(?!=)", prep["words"])
            limit = int(prep["minutes"])
            # Whole minutes: "under 20" means 19 or less
            if strict and not prep["tail"]:
                limit -= 1
            found["max_prep_minutes"] = limit
            # Don't read the same number again as a price
            text = text[:prep.start()] + text[prep.end():]

        # Remembered across follow-up answers until the user changes it
        if ANY_DISH.search(text):
            found.pop("dish", None)

        dishes = DISH.findall(text)
        if dishes:
            found["dish"] = dishes[-1]

        cities = CITY.findall(text)
        if cities:
            found["city"] = CITIES[cities[-1]]

        cuisines = CUISINE.findall(text)
        if cuisines:
            if cuisines[-1] == "any cuisine":
                found.pop("cuisine", None)
            else:
                found["cuisine"] = cuisines[-1]

        spice = read_spice(text)
        if spice:
            match, key, level = spice
            # The newest spice request replaces the older one
            found.pop("min_spice", None)
            found.pop("max_spice", None)
            found[key] = level
            text = text[:match.start()] + " " + text[match.end():]

        price = PRICE.search(text)
        if price:
            found["max_price"] = float(price.group(1) or price.group(2))

        if re.search(r"\bnon[- ]?" + VEG_WORD + r"\b", text):
            found["veg_type"] = "nonveg"
        elif re.search(r"\beggetarian\b", text):
            found["veg_type"] = "eggetarian"
        elif re.search(r"\b" + VEG_WORD + r"\b", text):
            found["veg_type"] = "veg"

        # Detect Jain food preference
        if re.search(r"\bjain\b", text):
            found["jain_friendly"] = True

    # Lists can be converted to JSON, sets cannot
    found["allergens"] = sorted(found["allergens"])

    return found


def passes(dish, limits):

    if not is_allowed(dish, sorted(limits["allergens"])):
        return False

    if "dish" in limits:
        name = str(dish.get("dish_name") or dish.get("name") or "").lower()
        if limits["dish"] not in name:
            return False

    if "max_price" in limits:
        price = dish.get("price")
        if price is None or float(price) > limits["max_price"]:
            return False

    if "max_spice" in limits:
        spice = dish.get("spice_level")
        if spice is None or int(spice) > limits["max_spice"]:
            return False

    if "min_spice" in limits:
        spice = dish.get("spice_level")
        if spice is None or int(spice) < limits["min_spice"]:
            return False

    if "max_prep_minutes" in limits:
        prep = dish.get("prep_minutes")
        if prep is None or int(prep) > limits["max_prep_minutes"]:
            return False

    # Menu rows have no cuisine column, so only check rows that do
    if "cuisine" in limits and "cuisine" in dish:
        if limits["cuisine"] not in str(dish["cuisine"]).lower():
            return False

    if limits.get("jain_friendly"):
        # A dish with no Jain flag is left out
        flag = str(dish.get("jain_friendly", "")).lower()
        if flag not in ("true", "1", "yes"):
            return False

    wanted = limits.get("veg_type")
    if wanted:
        allowed = {"veg", "eggetarian"} if wanted == "eggetarian" else {wanted}
        if str(dish.get("veg_type", "")).lower() not in allowed:
            return False

    return True


# ==========================================
# ORDER PREVIEW AND PLACEMENT (no AI involved)
# ==========================================

# Pending confirmation ID per user. Kept in memory: cleared on restart.
PENDING = {}

PREVIEW_REQUEST = re.compile(
    r"\b(?:preview|check ?out|place (?:my |the |this )?order)\b",
    re.IGNORECASE
)


# Order ID awaiting a yes, per user. Cleared on restart.
PENDING_CANCEL = {}

CANCEL_REQUEST = re.compile(
    r"\bcancel(?:\s+(?:my|the))?(?:\s+order)?(?:\s+(?:number|no\.?|id))?"
    r"\s*#?\s*(\d+)\b",
    re.IGNORECASE
)


TRACK_REQUEST = re.compile(
    r"(?:\btrack(?:\s+(?:my|the))?(?:\s+order)?(?:\s+(?:number|id))?"
    r"|\b(?:status of|where is)(?:\s+(?:my|the))?\s+order"
    r"|\border(?=\s*#?\s*\d+\s+status))"
    r"\s*#?\s*(\d+)\b",
    re.IGNORECASE
)


def user_key(access_token):
    return hashlib.sha256(access_token.strip().encode()).hexdigest()


async def call_order_tool(session, name, arguments):
    try:
        result = await session.call_tool(name, arguments=arguments)
        data = parse_output(get_tool_result(result))
        data = data.get("result", data)
        if result.isError or "error" in data:
            return None, str(data.get("error", "The request failed."))
        return data, None
    except Exception as error:
        print("ORDER TOOL ERROR:", name, repr(error))
        return None, None


async def preview(session, access_token):
    key = user_key(access_token)
    PENDING.pop(key, None)

    data, problem = await call_order_tool(
        session, "preview_order", {"access_token": access_token}
    )

    if data is None:
        return problem or "I couldn't create the preview.", "error"

    PENDING[key] = data["confirmation_id"]

    lines = ["Order preview:", ""]
    lines += [
        f"- {item['quantity']} x {item['dish_name']}: ₹{item['line_total']}"
        for item in data["items"]
    ]
    lines += [
        "",
        f"Total: ₹{data['total_amount']}",
        f"Delivery address: {data['delivery_address']}",
        f"Confirmation ID: {data['confirmation_id']}",
        "",
        "Do you confirm this order?",
    ]

    return "\n".join(lines), "success"


async def place(session, access_token):
    # Remove first, so one preview can never be used twice
    confirmation_id = PENDING.pop(user_key(access_token), None)

    if not confirmation_id:
        return "There is no pending preview. Say 'preview my order'.", "error"

    data, problem = await call_order_tool(session, "place_order", {
        "access_token": access_token,
        "confirmation_id": confirmation_id
    })

    if data is None:
        return (
            problem or "I couldn't tell whether the order was placed. "
                       "Check your orders before trying again."
        ), "error"

    return (
        f"Order {data['order_id']} placed. Status: {data['status']}. "
        f"Total: ₹{data['total_amount']}."
    ), "success"


async def cancel(session, access_token, order_id):
    data, problem = await call_order_tool(session, "cancel_order", {
        "access_token": access_token,
        "order_id": order_id
    })

    # Report success only if the server says the order is cancelled
    if data is None or data.get("status") != "CANCELLED":
        return (
            problem or f"I couldn't tell whether order {order_id} was "
                       "cancelled. Track it before trying again."
        ), "error"

    return f"Order {order_id} has been cancelled.", "success"


async def track(session, access_token, order_id):
    data, problem = await call_order_tool(session, "track_order", {
        "access_token": access_token,
        "order_id": order_id
    })

    order = data.get("order") if data else None

    if not order:
        return problem or "I couldn't check that order. Try again.", "error"

    lines = [
        f"Order {order['order_id']}: {order['status']}",
        f"Total: ₹{order['total_amount']}",
    ]
    lines += [
        f"- {item['quantity']} x {item['dish_name']}"
        for item in data.get("items", [])
    ]

    return "\n".join(lines), "success"


def cancel_reply(reply, status=None):
    log = [{"tool": "cancel_order", "status": status}] if status else []
    return {"reply": reply, "toolCalls": log}



async def handle_order(session, access_token, messages):
    """Return a reply for order actions, otherwise None."""

    latest = str(messages[-1]["content"])

    previous = (
        str(messages[-2]["content"]).lower()
        if len(messages) > 1 and messages[-2]["role"] == "assistant"
        else ""
    )

    request = CANCEL_REQUEST.search(latest)

    # Read pending cancellation without removing it immediately.
    pending = (
        PENDING_CANCEL.get(user_key(access_token))
        if access_token else None
    )

    # Handle the user's answer to a cancellation confirmation.
    if (
        pending is not None
        and f"cancellation of order {pending}?" in previous
    ):
        key = user_key(access_token)

        if confirmation_is_valid(
            "cancel_order", {"order_id": pending}, messages
        ):
            PENDING_CANCEL.pop(key, None)

            return cancel_reply(
                *await cancel(session, access_token, pending)
            )

        if latest.lower().strip(" .!") in ("no", "no thanks"):
            PENDING_CANCEL.pop(key, None)

            return cancel_reply(
                f"Okay, order {pending} was not cancelled."
            )

        # An unclear yes must not cancel the order.
        if re.match(
            r"\s*(?:yes|yeah|yep|ok|okay|sure|confirm)\b",
            latest,
            re.IGNORECASE
        ):
            return cancel_reply(
                f"Please reply with a clear yes or no.\n"
                f"Do you confirm cancellation of order {pending}?",
                "confirmation_required"
            )

        # A different message abandons the old cancellation request.
        PENDING_CANCEL.pop(key, None)

    # Start a new cancellation request.
    if request or re.search(r"\bcancel\b.*\border\b", latest, re.IGNORECASE):

        if not access_token:
            return cancel_reply("Please log in first.", "login_required")

        if not request:
            return cancel_reply(
                "Type 'cancel order' followed by the order ID."
            )

        order_id = int(request.group(1))
        key = user_key(access_token)

        PENDING_CANCEL[key] = order_id
        PENDING.pop(key, None)

        return cancel_reply(
            f"Do you confirm cancellation of order {order_id}?",
            "confirmation_required"
        )

    # Check whether the user is answering an order preview.
    answering = (
        len(messages) > 1
        and messages[-2]["role"] == "assistant"
        and PLACE_PHRASE in str(messages[-2]["content"]).lower()
    )

    # Handle tracking directly from the database.
    tracking = TRACK_REQUEST.search(latest)

    if tracking or re.search(r"\btrack\b", latest, re.IGNORECASE):

        if not access_token:
            reply, status = "Please log in first.", "login_required"

        elif not tracking:
            reply = "Type 'track order' followed by the order ID."
            status = None

        else:
            reply, status = await track(
                session,
                access_token,
                int(tracking.group(1))
            )

        log = (
            [{"tool": "track_order", "status": status}]
            if status else []
        )

        return {
            "reply": reply,
            "toolCalls": log
        }

    # Handle order placement confirmation.
    if answering and confirmation_is_valid(
        "place_order", {}, messages
    ):
        tool, action = "place_order", place

    elif (
        answering
        and latest.strip(" .!").lower() in ("no", "no thanks")
    ):
        if access_token:
            PENDING.pop(user_key(access_token), None)

        return {
            "reply": "Okay, I haven't placed the order.",
            "toolCalls": []
        }

    elif (
        PREVIEW_REQUEST.search(latest)
        and "cancel" not in latest.lower()
    ):
        tool, action = "preview_order", preview

    else:
        return None

    if not access_token:
        return {
            "reply": "Please log in first.",
            "toolCalls": [
                {"tool": tool, "status": "login_required"}
            ]
        }

    reply, status = await action(session, access_token)

    return {
        "reply": reply,
        "toolCalls": [
            {"tool": tool, "status": status}
        ]
    }


# ==========================================
# CHECK USER CONFIRMATION
# ==========================================

def confirmation_is_valid(tool_name, arguments, messages):

    if tool_name not in CONFIRMED_TOOLS:
        return True

    # The history must end with: assistant question, then user answer
    if len(messages) < 2:
        return False

    question, answer = messages[-2], messages[-1]

    if question["role"] != "assistant" or answer["role"] != "user":
        return False

    user_text = str(answer["content"]).lower()
    user_text = " ".join(user_text.replace(",", " ").split()).strip(" .!")

    confirmation_words = {
        "yes",
        "confirm",
        "yes confirm",
        "confirm order",
        "yes place order",
        "yes place the order",
        "yes cancel",
        "yes cancel it",
        "confirm cancellation",
    }

    if user_text not in confirmation_words:
        return False

    assistant_text = str(question["content"]).lower()

    if tool_name == "place_order":
        return PLACE_PHRASE in assistant_text

    order_id = str(arguments.get("order_id", "")).lower()

    return CANCEL_PHRASE in assistant_text and order_id in assistant_text


# ==========================================
# RUN ONE TOOL CALL
# ==========================================

async def run_tool(session, tool_name, arguments, tools_by_name,
                   access_token, messages, completed_actions):

    if tool_name not in tools_by_name:
        return f"Unknown MCP tool: {tool_name}", "unknown_tool"

    if tool_name in PROTECTED_TOOLS and not access_token:
        return (
            "LOGIN_REQUIRED: The user must log in before using this feature.",
            "login_required"
        )

    if tool_name in CONFIRMED_TOOLS:

        # One confirmation allows one action, never a repeat
        if completed_actions:
            return (
                "ALREADY_DONE: One order action was already attempted. "
                "Do not repeat it.",
                "blocked_duplicate"
            )

        if not confirmation_is_valid(tool_name, arguments, messages):
            question = (
                "Do you confirm this order?"
                if tool_name == "place_order"
                else "Do you confirm cancellation of order <order id>?"
            )
            return (
                "CONFIRMATION_REQUIRED: Ask the user exactly: "
                f"'{question}'",
                "confirmation_required"
            )

        completed_actions.add(tool_name)

    schema = tools_by_name[tool_name].inputSchema

    if "access_token" in schema.get("properties", {}) and access_token:
        arguments = {**arguments, "access_token": access_token}

    try:
        result = await session.call_tool(tool_name, arguments=arguments)
    except Exception as error:
        print("Tool failed:", tool_name, repr(error))
        return f"The tool {tool_name} failed.", "error"

    output = get_tool_result(result)

    print("Output:", output)

    failed = result.isError

    try:
        data = parse_output(output)
        if isinstance(data, dict):
            data = data.get("result", data)
            failed = failed or (isinstance(data, dict) and "error" in data)
    except ValueError:
        pass  # Not JSON, so rely on result.isError

    return output, "error" if failed else "success"


# ==========================================
# STREAM ONE OLLAMA REPLY
# ==========================================

async def ask_ollama(client, payload, emit):
    """Read Ollama's stream and return the complete assistant message.

    Text is forwarded as it arrives, unless emit is None.
    """

    content, tool_calls, finished = "", [], False

    async with client.stream(
        "POST", OLLAMA_URL, json={**payload, "stream": True, "keep_alive": KEEP_ALIVE}
    ) as response:

        if response.status_code != 200:
            await response.aread()
            raise RuntimeError("Ollama error: " + response.text)

        # Ollama sends one JSON object per line
        async for line in response.aiter_lines():

            if not line.strip():
                continue

            chunk = json.loads(line)

            if "error" in chunk:
                raise RuntimeError("Ollama error: " + str(chunk["error"]))

            message = chunk.get("message", {})
            tool_calls += message.get("tool_calls") or []

            token = message.get("content") or ""
            content += token

            if token and emit:
                await emit(token)

            finished = finished or chunk.get("done", False)

    if not finished:
        raise RuntimeError("Ollama stream ended early.")

    result = {"role": "assistant", "content": content}

    if tool_calls:
        result["tool_calls"] = tool_calls

    return result


# ==========================================
# AGENT LOOP
# ==========================================

async def run_agent(request: ChatRequest, emit):

    messages = [
        {
            "role": message["role"],
            "content": message.get("content") or ""
        }
        for message in request.messages[-20:]
        if message.get("role") in {"user", "assistant"}
    ]

    if not messages or messages[-1]["role"] != "user":

        raise HTTPException(
            status_code=400,
            detail="Please provide a message."
        )

    conversation = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ] + messages

    limits = read_constraints(messages)

    if limits["unknown_allergy"]:
        return {
            "reply": "I can't reliably filter for that allergy. "
                     "Please check with the restaurant directly.",
            "toolCalls": []
        }

    # Handle simple greetings without connecting to MCP
    if GREETING_QUERY.fullmatch(messages[-1]["content"].strip()):
        try:
            async with httpx.AsyncClient(timeout=OLLAMA_TIMEOUT) as client:
                greeting = await ask_ollama(
                    client,
                    {
                        "model": MODEL,
                        "messages": conversation,
                        "options": {
                            "temperature": 0.3,
                            "num_ctx": 4096
                        }
                    },
                    emit
                )
        except Exception:
            traceback.print_exc()
            raise HTTPException(
                status_code=500,
                detail="The Twiggy agent hit an error. Check Ollama."
            )

        return {
            "reply": greeting.get("content") or "Hello! How can I help you today?",
            "toolCalls": []
        }

    tool_log = []
    completed_actions = set()

    try:

        async with streamablehttp_client(MCP_URL) as (
            read_stream,
            write_stream,
            _
        ):

            async with ClientSession(read_stream, write_stream) as session:

                await session.initialize()

                order_reply = await handle_order(
                    session, request.accessToken, messages
                )

                if order_reply:
                    return order_reply

                available_tools = await session.list_tools()

                tools_by_name = {
                    tool.name: tool
                    for tool in available_tools.tools
                }

                ollama_tools = convert_mcp_tools(available_tools.tools)

                print("\nAVAILABLE MCP TOOLS:", ", ".join(tools_by_name))

                async with httpx.AsyncClient(timeout=OLLAMA_TIMEOUT) as client:

                    for iteration in range(8):

                        print(f"\nAI REQUEST NUMBER: {iteration + 1}")

                        # Hold text that a direct search may replace
                        hold = not tool_log and bool(
                            FOOD_QUERY.search(messages[-1]["content"])
                            or (
                                len(messages) > 1
                                and CITY_QUESTION in str(messages[-2]["content"])
                            )
                        )

                        assistant_message = await ask_ollama(
                            client,
                            {
                                "model": MODEL,
                                "messages": conversation,
                                "tools": ollama_tools,
                                "options": {
                                    "temperature": 0,
                                    "num_ctx": 8192
                                }
                            },
                            None if hold else emit
                        )

                        conversation.append(assistant_message)

                        tool_calls = assistant_message.get("tool_calls") or []

                        if not tool_calls:

                            # The user is replying to the city question
                            answered_city = (
                                len(messages) > 1
                                and CITY_QUESTION in str(messages[-2]["content"])
                                and "city" in limits
                            )

                            # Llama skipped the search, so run it here
                            if not tool_log and (
                                answered_city
                                or FOOD_QUERY.search(messages[-1]["content"])
                            ):
                                if "city" not in limits:
                                    return {
                                        "reply": CITY_QUESTION,
                                        "toolCalls": tool_log
                                    }

                                # If answering the city question, look at
                                # the request that came before it
                                request_text = messages[-1]["content"]
                                if answered_city and len(messages) > 2:
                                    request_text = messages[-3]["content"]

                                wants_places = (
                                    "restaurant" in request_text.lower()
                                )
                                print("No tool call from Llama. Searching directly.")
                                tool_calls = [{"function": {
                                    "name": ("search_restaurants" if wants_places
                                             else "search_dishes"),
                                    "arguments": {"city": limits["city"]}
                                }}]
                                conversation[-1] = {
                                    "role": "assistant",
                                    "content": "",
                                    "tool_calls": tool_calls
                                }

                        if not tool_calls:

                            return {
                                "reply": (
                                    assistant_message.get("content")
                                    or "I couldn't generate a response."
                                ),
                                "toolCalls": tool_log
                            }

                        search_replies = []

                        for tool_call in tool_calls:

                            function = tool_call.get("function", {})
                            tool_name = function.get("name", "")
                            arguments = clean_arguments(
                                function.get("arguments")
                            )

                            print("Tool:", tool_name)

                            if tool_name in ("search_dishes", "search_restaurants"):
                                # Only trust a city read from the user's words,
                                # so a dish name can't be used as a city
                                arguments.pop("city", None)

                                if "city" in limits:
                                    arguments["city"] = limits["city"]

                                if not arguments.get("city"):
                                    return {
                                        "reply": CITY_QUESTION,
                                        "toolCalls": tool_log
                                    }

                            # Don't rely on Llama to pass the limits on
                            if tool_name == "search_dishes":
                                for key in ("cuisine", "max_price", "max_spice",
                                            "min_spice", "veg_type", "max_prep_minutes",
                                            "jain_friendly"):
                                    if key in limits:
                                        arguments[key] = limits[key]

                                if limits["allergens"]:
                                    arguments["exclude_allergens"] = limits["allergens"]

                                # Send the dish name under the tool's own parameter
                                if "dish" in limits and tool_name in tools_by_name:
                                    params = tools_by_name[tool_name].inputSchema.get(
                                        "properties", {}
                                    )
                                    keyword = next(
                                        (k for k in KEYWORD_PARAMS if k in params),
                                        None
                                    )
                                    if keyword:
                                        arguments[keyword] = limits["dish"]

                            print("Arguments:", arguments)

                            # Llama is never allowed to cancel directly
                            if tool_name == "cancel_order":
                                return cancel_reply(
                                    "Type 'cancel order' followed by the order ID."
                                )

                            # Status comes from the database, not from Llama
                            if tool_name == "track_order":
                                order_id = str(
                                    arguments.get("order_id", "")
                                ).strip()
                                typed = re.findall(
                                    r"\d+", str(messages[-1]["content"])
                                )

                                if not request.accessToken:
                                    reply, status = "Please log in first.", "login_required"
                                elif order_id not in typed:
                                    # Never look up an ID the user didn't type
                                    reply, status = (
                                        "Type 'track order' followed by the order ID.",
                                        "error"
                                    )
                                else:
                                    reply, status = await track(
                                        session, request.accessToken, int(order_id)
                                    )

                                tool_log.append({"tool": tool_name, "status": status})
                                return {"reply": reply, "toolCalls": tool_log}

                            if tool_name in ("preview_order", "place_order"):
                                if not request.accessToken:
                                    reply, status = "Please log in first.", "login_required"
                                elif tool_name == "preview_order":
                                    reply, status = await preview(
                                        session, request.accessToken
                                    )
                                else:
                                    reply, status = (
                                        "Say 'preview my order' first.",
                                        "confirmation_required"
                                    )
                                tool_log.append({"tool": tool_name, "status": status})
                                return {"reply": reply, "toolCalls": tool_log}

                            tool_output, status = await run_tool(
                                session,
                                tool_name,
                                arguments,
                                tools_by_name,
                                request.accessToken,
                                messages,
                                completed_actions
                            )

                            tool_log.append({
                                "tool": tool_name,
                                "status": status
                            })

                            conversation.append({
                                "role": "tool",
                                "tool_name": tool_name,
                                "content": tool_output
                            })

                            # get_menu is unfiltered, so filter it here too
                            if status == "success" and (
                                tool_name.startswith("search_")
                                or tool_name == "get_menu"
                            ):
                                print("Raw result:", tool_output)
                                data = tool_output
                                if tool_name == "get_menu":
                                    data = parse_output(tool_output)
                                    data = data.get("result", data)
                                    data = json.dumps(data.get("menu"))
                                search_replies.append(format_results(
                                    data,
                                    # A menu request shows the whole menu
                                    {k: v for k, v in limits.items()
                                     if k != "dish" or tool_name != "get_menu"},
                                    tool_name != "search_restaurants"
                                ))

                            elif tool_name.startswith("search_"):
                                print("Search failed:", tool_output)
                                search_replies.append(
                                    "The database search failed. Please try again."
                                )

                        # Return database results directly, not AI text
                        if search_replies:
                            if DELIVERY.search(messages[-1]["content"].lower()):
                                search_replies.append(
                                    "Delivery time isn't available, so I "
                                    "haven't filtered by it."
                                )

                            return {
                                "reply": "\n\n".join(search_replies),
                                "toolCalls": tool_log
                            }

                return {
                    "reply": (
                        "I reached the tool-call limit. "
                        "Please try asking again."
                    ),
                    "toolCalls": tool_log
                }

    except Exception:

        print("\n========== TWIGGY AGENT ERROR ==========")
        traceback.print_exc()
        print("========================================")

        raise HTTPException(
            status_code=500,
            detail=(
                "The Twiggy agent hit an error. "
                "Check the agent terminal, the MCP server and Ollama."
            )
        )


# ==========================================
# CHAT ENDPOINT
# ==========================================

def event(kind, data):
    return json.dumps({"type": kind, **data}, ensure_ascii=False) + "\n"


@app.post("/api/chat")
async def chat(request: ChatRequest):

    queue = asyncio.Queue()

    async def emit(text):
        await queue.put(("token", {"text": text}))

    # The MCP session must open and close inside one task
    async def worker():
        try:
            await queue.put(("done", await run_agent(request, emit)))
        except Exception as error:
            await queue.put(("error", error))

    task = asyncio.create_task(worker())
    kind, data = await queue.get()

    # Nothing was streamed: same JSON and error codes as before
    if kind == "error":
        raise data

    if kind == "done":
        return data

    async def body(kind, data):
        try:
            while kind != "error":
                yield event(kind, data)

                if kind == "done":
                    return

                kind, data = await queue.get()

            yield event("error", {"detail": "The Twiggy agent hit an error."})

        finally:
            # Stop the agent if the browser disconnects
            if not task.done():
                task.cancel()

    return StreamingResponse(
        body(kind, data),
        media_type="application/x-ndjson"
    )