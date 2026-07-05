import pandas as pd
import numpy as np
import os
import time
import dotenv
import ast
import contextvars
from enum import Enum
from sqlalchemy.sql import text
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Union
from sqlalchemy import create_engine, Engine
from smolagents import tool, ToolCallingAgent, OpenAIServerModel

# Create an SQLite database
db_engine = create_engine("sqlite:///munder_difflin.db")

# List containing the different kinds of papers 
paper_supplies = [
    # Paper Types (priced per sheet unless specified)
    {"item_name": "A4 paper",                         "category": "paper",        "unit_price": 0.05},
    {"item_name": "Letter-sized paper",              "category": "paper",        "unit_price": 0.06},
    {"item_name": "Cardstock",                        "category": "paper",        "unit_price": 0.15},
    {"item_name": "Colored paper",                    "category": "paper",        "unit_price": 0.10},
    {"item_name": "Glossy paper",                     "category": "paper",        "unit_price": 0.20},
    {"item_name": "Matte paper",                      "category": "paper",        "unit_price": 0.18},
    {"item_name": "Recycled paper",                   "category": "paper",        "unit_price": 0.08},
    {"item_name": "Eco-friendly paper",               "category": "paper",        "unit_price": 0.12},
    {"item_name": "Poster paper",                     "category": "paper",        "unit_price": 0.25},
    {"item_name": "Banner paper",                     "category": "paper",        "unit_price": 0.30},
    {"item_name": "Kraft paper",                      "category": "paper",        "unit_price": 0.10},
    {"item_name": "Construction paper",               "category": "paper",        "unit_price": 0.07},
    {"item_name": "Wrapping paper",                   "category": "paper",        "unit_price": 0.15},
    {"item_name": "Glitter paper",                    "category": "paper",        "unit_price": 0.22},
    {"item_name": "Decorative paper",                 "category": "paper",        "unit_price": 0.18},
    {"item_name": "Letterhead paper",                 "category": "paper",        "unit_price": 0.12},
    {"item_name": "Legal-size paper",                 "category": "paper",        "unit_price": 0.08},
    {"item_name": "Crepe paper",                      "category": "paper",        "unit_price": 0.05},
    {"item_name": "Photo paper",                      "category": "paper",        "unit_price": 0.25},
    {"item_name": "Uncoated paper",                   "category": "paper",        "unit_price": 0.06},
    {"item_name": "Butcher paper",                    "category": "paper",        "unit_price": 0.10},
    {"item_name": "Heavyweight paper",                "category": "paper",        "unit_price": 0.20},
    {"item_name": "Standard copy paper",              "category": "paper",        "unit_price": 0.04},
    {"item_name": "Bright-colored paper",             "category": "paper",        "unit_price": 0.12},
    {"item_name": "Patterned paper",                  "category": "paper",        "unit_price": 0.15},

    # Product Types (priced per unit)
    {"item_name": "Paper plates",                     "category": "product",      "unit_price": 0.10},  # per plate
    {"item_name": "Paper cups",                       "category": "product",      "unit_price": 0.08},  # per cup
    {"item_name": "Paper napkins",                    "category": "product",      "unit_price": 0.02},  # per napkin
    {"item_name": "Disposable cups",                  "category": "product",      "unit_price": 0.10},  # per cup
    {"item_name": "Table covers",                     "category": "product",      "unit_price": 1.50},  # per cover
    {"item_name": "Envelopes",                        "category": "product",      "unit_price": 0.05},  # per envelope
    {"item_name": "Sticky notes",                     "category": "product",      "unit_price": 0.03},  # per sheet
    {"item_name": "Notepads",                         "category": "product",      "unit_price": 2.00},  # per pad
    {"item_name": "Invitation cards",                 "category": "product",      "unit_price": 0.50},  # per card
    {"item_name": "Flyers",                           "category": "product",      "unit_price": 0.15},  # per flyer
    {"item_name": "Party streamers",                  "category": "product",      "unit_price": 0.05},  # per roll
    {"item_name": "Decorative adhesive tape (washi tape)", "category": "product", "unit_price": 0.20},  # per roll
    {"item_name": "Paper party bags",                 "category": "product",      "unit_price": 0.25},  # per bag
    {"item_name": "Name tags with lanyards",          "category": "product",      "unit_price": 0.75},  # per tag
    {"item_name": "Presentation folders",             "category": "product",      "unit_price": 0.50},  # per folder

    # Large-format items (priced per unit)
    {"item_name": "Large poster paper (24x36 inches)", "category": "large_format", "unit_price": 1.00},
    {"item_name": "Rolls of banner paper (36-inch width)", "category": "large_format", "unit_price": 2.50},

    # Specialty papers
    {"item_name": "100 lb cover stock",               "category": "specialty",    "unit_price": 0.50},
    {"item_name": "80 lb text paper",                 "category": "specialty",    "unit_price": 0.40},
    {"item_name": "250 gsm cardstock",                "category": "specialty",    "unit_price": 0.30},
    {"item_name": "220 gsm poster paper",             "category": "specialty",    "unit_price": 0.35},
]

# Given below are some utility functions you can use to implement your multi-agent system

def generate_sample_inventory(paper_supplies: list, coverage: float = 0.4, seed: int = 137) -> pd.DataFrame:
    """
    Generate inventory for exactly a specified percentage of items from the full paper supply list.

    This function randomly selects exactly `coverage` × N items from the `paper_supplies` list,
    and assigns each selected item:
    - a random stock quantity between 200 and 800,
    - a minimum stock level between 50 and 150.

    The random seed ensures reproducibility of selection and stock levels.

    Args:
        paper_supplies (list): A list of dictionaries, each representing a paper item with
                               keys 'item_name', 'category', and 'unit_price'.
        coverage (float, optional): Fraction of items to include in the inventory (default is 0.4, or 40%).
        seed (int, optional): Random seed for reproducibility (default is 137).

    Returns:
        pd.DataFrame: A DataFrame with the selected items and assigned inventory values, including:
                      - item_name
                      - category
                      - unit_price
                      - current_stock
                      - min_stock_level
    """
    # Ensure reproducible random output
    np.random.seed(seed)

    # Calculate number of items to include based on coverage
    num_items = int(len(paper_supplies) * coverage)

    # Randomly select item indices without replacement
    selected_indices = np.random.choice(
        range(len(paper_supplies)),
        size=num_items,
        replace=False
    )

    # Extract selected items from paper_supplies list
    selected_items = [paper_supplies[i] for i in selected_indices]

    # Construct inventory records
    inventory = []
    for item in selected_items:
        inventory.append({
            "item_name": item["item_name"],
            "category": item["category"],
            "unit_price": item["unit_price"],
            "current_stock": np.random.randint(200, 800),  # Realistic stock range
            "min_stock_level": np.random.randint(50, 150)  # Reasonable threshold for reordering
        })

    # Return inventory as a pandas DataFrame
    return pd.DataFrame(inventory)

def init_database(db_engine: Engine, seed: int = 137) -> Engine:    
    """
    Set up the Munder Difflin database with all required tables and initial records.

    This function performs the following tasks:
    - Creates the 'transactions' table for logging stock orders and sales
    - Loads customer inquiries from 'quote_requests.csv' into a 'quote_requests' table
    - Loads previous quotes from 'quotes.csv' into a 'quotes' table, extracting useful metadata
    - Generates a random subset of paper inventory using `generate_sample_inventory`
    - Inserts initial financial records including available cash and starting stock levels

    Args:
        db_engine (Engine): A SQLAlchemy engine connected to the SQLite database.
        seed (int, optional): A random seed used to control reproducibility of inventory stock levels.
                              Default is 137.

    Returns:
        Engine: The same SQLAlchemy engine, after initializing all necessary tables and records.

    Raises:
        Exception: If an error occurs during setup, the exception is printed and raised.
    """
    try:
        # ----------------------------
        # 1. Create an empty 'transactions' table schema
        # ----------------------------
        transactions_schema = pd.DataFrame({
            "id": [],
            "item_name": [],
            "transaction_type": [],  # 'stock_orders' or 'sales'
            "units": [],             # Quantity involved
            "price": [],             # Total price for the transaction
            "transaction_date": [],  # ISO-formatted date
        })
        transactions_schema.to_sql("transactions", db_engine, if_exists="replace", index=False)

        # Set a consistent starting date
        initial_date = datetime(2025, 1, 1).isoformat()

        # ----------------------------
        # 2. Load and initialize 'quote_requests' table
        # ----------------------------
        quote_requests_df = pd.read_csv("quote_requests.csv")
        quote_requests_df["id"] = range(1, len(quote_requests_df) + 1)
        quote_requests_df.to_sql("quote_requests", db_engine, if_exists="replace", index=False)

        # ----------------------------
        # 3. Load and transform 'quotes' table
        # ----------------------------
        quotes_df = pd.read_csv("quotes.csv")
        quotes_df["request_id"] = range(1, len(quotes_df) + 1)
        quotes_df["order_date"] = initial_date

        # Unpack metadata fields (job_type, order_size, event_type) if present
        if "request_metadata" in quotes_df.columns:
            quotes_df["request_metadata"] = quotes_df["request_metadata"].apply(
                lambda x: ast.literal_eval(x) if isinstance(x, str) else x
            )
            quotes_df["job_type"] = quotes_df["request_metadata"].apply(lambda x: x.get("job_type", ""))
            quotes_df["order_size"] = quotes_df["request_metadata"].apply(lambda x: x.get("order_size", ""))
            quotes_df["event_type"] = quotes_df["request_metadata"].apply(lambda x: x.get("event_type", ""))

        # Retain only relevant columns
        quotes_df = quotes_df[[
            "request_id",
            "total_amount",
            "quote_explanation",
            "order_date",
            "job_type",
            "order_size",
            "event_type"
        ]]
        quotes_df.to_sql("quotes", db_engine, if_exists="replace", index=False)

        # ----------------------------
        # 4. Generate inventory and seed stock
        # ----------------------------
        inventory_df = generate_sample_inventory(paper_supplies, seed=seed)

        # Seed initial transactions
        initial_transactions = []

        # Add a starting cash balance via a dummy sales transaction
        initial_transactions.append({
            "item_name": None,
            "transaction_type": "sales",
            "units": None,
            "price": 50000.0,
            "transaction_date": initial_date,
        })

        # Add one stock order transaction per inventory item
        for _, item in inventory_df.iterrows():
            initial_transactions.append({
                "item_name": item["item_name"],
                "transaction_type": "stock_orders",
                "units": item["current_stock"],
                "price": item["current_stock"] * item["unit_price"],
                "transaction_date": initial_date,
            })

        # Commit transactions to database
        pd.DataFrame(initial_transactions).to_sql("transactions", db_engine, if_exists="append", index=False)

        # Save the inventory reference table
        inventory_df.to_sql("inventory", db_engine, if_exists="replace", index=False)

        return db_engine

    except Exception as e:
        print(f"Error initializing database: {e}")
        raise

def create_transaction(
    item_name: str,
    transaction_type: str,
    quantity: int,
    price: float,
    date: Union[str, datetime],
) -> int:
    """
    This function records a transaction of type 'stock_orders' or 'sales' with a specified
    item name, quantity, total price, and transaction date into the 'transactions' table of the database.

    Args:
        item_name (str): The name of the item involved in the transaction.
        transaction_type (str): Either 'stock_orders' or 'sales'.
        quantity (int): Number of units involved in the transaction.
        price (float): Total price of the transaction.
        date (str or datetime): Date of the transaction in ISO 8601 format.

    Returns:
        int: The ID of the newly inserted transaction.

    Raises:
        ValueError: If `transaction_type` is not 'stock_orders' or 'sales'.
        Exception: For other database or execution errors.
    """
    try:
        # Convert datetime to ISO string if necessary
        date_str = date.isoformat() if isinstance(date, datetime) else date

        # Validate transaction type
        if transaction_type not in {"stock_orders", "sales"}:
            raise ValueError("Transaction type must be 'stock_orders' or 'sales'")

        # Prepare transaction record as a single-row DataFrame
        transaction = pd.DataFrame([{
            "item_name": item_name,
            "transaction_type": transaction_type,
            "units": quantity,
            "price": price,
            "transaction_date": date_str,
        }])

        # Insert the record into the database
        transaction.to_sql("transactions", db_engine, if_exists="append", index=False)

        # Fetch and return the ID of the inserted row
        result = pd.read_sql("SELECT last_insert_rowid() as id", db_engine)
        return int(result.iloc[0]["id"])

    except Exception as e:
        print(f"Error creating transaction: {e}")
        raise

def get_all_inventory(as_of_date: str) -> Dict[str, int]:
    """
    Retrieve a snapshot of available inventory as of a specific date.

    This function calculates the net quantity of each item by summing 
    all stock orders and subtracting all sales up to and including the given date.

    Only items with positive stock are included in the result.

    Args:
        as_of_date (str): ISO-formatted date string (YYYY-MM-DD) representing the inventory cutoff.

    Returns:
        Dict[str, int]: A dictionary mapping item names to their current stock levels.
    """
    # SQL query to compute stock levels per item as of the given date
    query = """
        SELECT
            item_name,
            SUM(CASE
                WHEN transaction_type = 'stock_orders' THEN units
                WHEN transaction_type = 'sales' THEN -units
                ELSE 0
            END) as stock
        FROM transactions
        WHERE item_name IS NOT NULL
        AND transaction_date <= :as_of_date
        GROUP BY item_name
        HAVING stock > 0
    """

    # Execute the query with the date parameter
    result = pd.read_sql(query, db_engine, params={"as_of_date": as_of_date})

    # Convert the result into a dictionary {item_name: stock}
    return dict(zip(result["item_name"], result["stock"]))

def get_stock_level(item_name: str, as_of_date: Union[str, datetime]) -> pd.DataFrame:
    """
    Retrieve the stock level of a specific item as of a given date.

    This function calculates the net stock by summing all 'stock_orders' and 
    subtracting all 'sales' transactions for the specified item up to the given date.

    Args:
        item_name (str): The name of the item to look up.
        as_of_date (str or datetime): The cutoff date (inclusive) for calculating stock.

    Returns:
        pd.DataFrame: A single-row DataFrame with columns 'item_name' and 'current_stock'.
    """
    # Convert date to ISO string format if it's a datetime object
    if isinstance(as_of_date, datetime):
        as_of_date = as_of_date.isoformat()

    # SQL query to compute net stock level for the item
    stock_query = """
        SELECT
            item_name,
            COALESCE(SUM(CASE
                WHEN transaction_type = 'stock_orders' THEN units
                WHEN transaction_type = 'sales' THEN -units
                ELSE 0
            END), 0) AS current_stock
        FROM transactions
        WHERE item_name = :item_name
        AND transaction_date <= :as_of_date
    """

    # Execute query and return result as a DataFrame
    return pd.read_sql(
        stock_query,
        db_engine,
        params={"item_name": item_name, "as_of_date": as_of_date},
    )

def get_supplier_delivery_date(input_date_str: str, quantity: int) -> str:
    """
    Estimate the supplier delivery date based on the requested order quantity and a starting date.

    Delivery lead time increases with order size:
        - ≤10 units: same day
        - 11–100 units: 1 day
        - 101–1000 units: 4 days
        - >1000 units: 7 days

    Args:
        input_date_str (str): The starting date in ISO format (YYYY-MM-DD).
        quantity (int): The number of units in the order.

    Returns:
        str: Estimated delivery date in ISO format (YYYY-MM-DD).
    """
    # Debug log (comment out in production if needed)
    print(f"FUNC (get_supplier_delivery_date): Calculating for qty {quantity} from date string '{input_date_str}'")

    # Attempt to parse the input date
    try:
        input_date_dt = datetime.fromisoformat(input_date_str.split("T")[0])
    except (ValueError, TypeError):
        # Fallback to current date on format error
        print(f"WARN (get_supplier_delivery_date): Invalid date format '{input_date_str}', using today as base.")
        input_date_dt = datetime.now()

    # Determine delivery delay based on quantity
    if quantity <= 10:
        days = 0
    elif quantity <= 100:
        days = 1
    elif quantity <= 1000:
        days = 4
    else:
        days = 7

    # Add delivery days to the starting date
    delivery_date_dt = input_date_dt + timedelta(days=days)

    # Return formatted delivery date
    return delivery_date_dt.strftime("%Y-%m-%d")

def get_cash_balance(as_of_date: Union[str, datetime]) -> float:
    """
    Calculate the current cash balance as of a specified date.

    The balance is computed by subtracting total stock purchase costs ('stock_orders')
    from total revenue ('sales') recorded in the transactions table up to the given date.

    Args:
        as_of_date (str or datetime): The cutoff date (inclusive) in ISO format or as a datetime object.

    Returns:
        float: Net cash balance as of the given date. Returns 0.0 if no transactions exist or an error occurs.
    """
    try:
        # Convert date to ISO format if it's a datetime object
        if isinstance(as_of_date, datetime):
            as_of_date = as_of_date.isoformat()

        # Query all transactions on or before the specified date
        transactions = pd.read_sql(
            "SELECT * FROM transactions WHERE transaction_date <= :as_of_date",
            db_engine,
            params={"as_of_date": as_of_date},
        )

        # Compute the difference between sales and stock purchases
        if not transactions.empty:
            total_sales = transactions.loc[transactions["transaction_type"] == "sales", "price"].sum()
            total_purchases = transactions.loc[transactions["transaction_type"] == "stock_orders", "price"].sum()
            return float(total_sales - total_purchases)

        return 0.0

    except Exception as e:
        print(f"Error getting cash balance: {e}")
        return 0.0


def generate_financial_report(as_of_date: Union[str, datetime]) -> Dict:
    """
    Generate a complete financial report for the company as of a specific date.

    This includes:
    - Cash balance
    - Inventory valuation
    - Combined asset total
    - Itemized inventory breakdown
    - Top 5 best-selling products

    Args:
        as_of_date (str or datetime): The date (inclusive) for which to generate the report.

    Returns:
        Dict: A dictionary containing the financial report fields:
            - 'as_of_date': The date of the report
            - 'cash_balance': Total cash available
            - 'inventory_value': Total value of inventory
            - 'total_assets': Combined cash and inventory value
            - 'inventory_summary': List of items with stock and valuation details
            - 'top_selling_products': List of top 5 products by revenue
    """
    # Normalize date input
    if isinstance(as_of_date, datetime):
        as_of_date = as_of_date.isoformat()

    # Get current cash balance
    cash = get_cash_balance(as_of_date)

    # Get current inventory snapshot
    inventory_df = pd.read_sql("SELECT * FROM inventory", db_engine)
    inventory_value = 0.0
    inventory_summary = []

    # Compute total inventory value and summary by item
    for _, item in inventory_df.iterrows():
        stock_info = get_stock_level(item["item_name"], as_of_date)
        stock = stock_info["current_stock"].iloc[0]
        item_value = stock * item["unit_price"]
        inventory_value += item_value

        inventory_summary.append({
            "item_name": item["item_name"],
            "stock": stock,
            "unit_price": item["unit_price"],
            "value": item_value,
        })

    # Identify top-selling products by revenue
    top_sales_query = """
        SELECT item_name, SUM(units) as total_units, SUM(price) as total_revenue
        FROM transactions
        WHERE transaction_type = 'sales' AND transaction_date <= :date
        GROUP BY item_name
        ORDER BY total_revenue DESC
        LIMIT 5
    """
    top_sales = pd.read_sql(top_sales_query, db_engine, params={"date": as_of_date})
    top_selling_products = top_sales.to_dict(orient="records")

    return {
        "as_of_date": as_of_date,
        "cash_balance": cash,
        "inventory_value": inventory_value,
        "total_assets": cash + inventory_value,
        "inventory_summary": inventory_summary,
        "top_selling_products": top_selling_products,
    }


def search_quote_history(search_terms: List[str], limit: int = 5) -> List[Dict]:
    """
    Retrieve a list of historical quotes that match any of the provided search terms.

    The function searches both the original customer request (from `quote_requests`) and
    the explanation for the quote (from `quotes`) for each keyword. Results are sorted by
    most recent order date and limited by the `limit` parameter.

    Args:
        search_terms (List[str]): List of terms to match against customer requests and explanations.
        limit (int, optional): Maximum number of quote records to return. Default is 5.

    Returns:
        List[Dict]: A list of matching quotes, each represented as a dictionary with fields:
            - original_request
            - total_amount
            - quote_explanation
            - job_type
            - order_size
            - event_type
            - order_date
    """
    conditions = []
    params = {}

    # Build SQL WHERE clause using LIKE filters for each search term
    for i, term in enumerate(search_terms):
        param_name = f"term_{i}"
        conditions.append(
            f"(LOWER(qr.response) LIKE :{param_name} OR "
            f"LOWER(q.quote_explanation) LIKE :{param_name})"
        )
        params[param_name] = f"%{term.lower()}%"

    # Combine conditions; fallback to always-true if no terms provided
    where_clause = " AND ".join(conditions) if conditions else "1=1"

    # Final SQL query to join quotes with quote_requests
    query = f"""
        SELECT
            qr.response AS original_request,
            q.total_amount,
            q.quote_explanation,
            q.job_type,
            q.order_size,
            q.event_type,
            q.order_date
        FROM quotes q
        JOIN quote_requests qr ON q.request_id = qr.id
        WHERE {where_clause}
        ORDER BY q.order_date DESC
        LIMIT {limit}
    """

    # Execute parameterized query
    with db_engine.connect() as conn:
        result = conn.execute(text(query), params)
        return [dict(row._mapping) for row in result]

########################
########################
########################
# YOUR MULTI AGENT STARTS HERE
########################
########################
########################

# ----------------------------------------------------------------------
# Scoped JSON envelope helpers
#
# Every tool and agent response in this system MUST be wrapped in one of
# these envelopes rather than returned as a bare dict, free text, or a
# raw Python object.
# ----------------------------------------------------------------------


class EnvelopeStatus(str, Enum):
    """Allowed `status` values for the scoped JSON envelope for better comms"""

    SUCCESS = "success"
    ERROR = "error"


def build_tool_envelope(
    status: EnvelopeStatus,
    request_id: str,
    data: Dict,
    errors: Optional[List[str]] = None,
) -> Dict:
    """
    Wrap a tool's output in the scoped JSON envelope

    Args:
        status: EnvelopeStatus.SUCCESS or EnvelopeStatus.ERROR.
        request_id: Identifier tying this response to its originating request.
        data: Tool-specific payload.
        errors: Error messages; empty on success.

    Returns:
        Dict: `{status, request_id, data, errors}`.
    """
    return {
        "status": status.value,
        "request_id": request_id,
        "data": data,
        "errors": errors or [],
    }


def build_agent_envelope(
    status: EnvelopeStatus,
    envelope_meta: Dict[str, str],
    result: Dict,
    errors: Optional[List[str]] = None,
) -> Dict:
    """
    Wrap an agent's output in the scoped JSON envelope

    `request_id` and `agent` are bundled into `envelope_meta` to keep this
    function within a four-parameter limit for readability

    Args:
        status: EnvelopeStatus.SUCCESS or EnvelopeStatus.ERROR.
        envelope_meta: Dict with keys "request_id" and "agent".
        result: Agent-specific payload.
        errors: Error messages; empty on success.

    Returns:
        Dict: `{status, request_id, agent, result, errors}`.
    """
    return {
        "status": status.value,
        "request_id": envelope_meta["request_id"],
        "agent": envelope_meta["agent"],
        "result": result,
        "errors": errors or [],
    }


# ----------------------------------------------------------------------
# Model and request-scoped context
# ----------------------------------------------------------------------

dotenv.load_dotenv()

# Default OpenAI-compatible model served through the Vocareum proxy.
DEFAULT_MODEL_ID = "gpt-4o-mini"

# The request identifier is assigned in plain Python at the delegation
# boundary (run_test_scenarios) and read by tools from here, so it never
# has to be supplied by an LLM as a tool argument.
current_request_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "current_request_id", default="unassigned"
)

# The request date is held in the same code custody as the request id: set at
# the delegation boundary and read by the date-sensitive tools, so stock, cash
# and delivery checks are always anchored to the real request date rather than
# a date the model might supply incorrectly.
current_request_date: contextvars.ContextVar[str] = contextvars.ContextVar(
    "current_request_date", default="1970-01-01"
)


def build_model() -> OpenAIServerModel:
    """
    Instantiate the OpenAI-compatible model from environment variables.

    Reads the API key and base URL loaded from the .env file. Construction
    performs no network call, so a missing key surfaces only on first use.

    Returns:
        OpenAIServerModel: Configured model for the agents.
    """
    return OpenAIServerModel(
        model_id=DEFAULT_MODEL_ID,
        api_base=os.getenv("OPENAI_BASE_URL"),
        api_key=os.getenv("UDACITY_OPENAI_API_KEY"),
    )


model = build_model()


def lead_days_between(start_date: str, delivery_date: str) -> int:
    """
    Compute whole days between two ISO dates.

    Args:
        start_date: Earlier date in ISO format (YYYY-MM-DD).
        delivery_date: Later date in ISO format (YYYY-MM-DD).

    Returns:
        int: Non-negative number of days from start_date to delivery_date.
    """
    start = datetime.fromisoformat(start_date.split("T")[0])
    end = datetime.fromisoformat(delivery_date.split("T")[0])
    return max((end - start).days, 0)


def get_unit_prices() -> Dict[str, float]:
    """
    Return the catalogue unit price for every inventory item.

    Returns:
        Dict[str, float]: Mapping of item name to its unit price.
    """
    prices = pd.read_sql("SELECT item_name, unit_price FROM inventory", db_engine)
    return dict(zip(prices["item_name"], prices["unit_price"].astype(float)))


# ----------------------------------------------------------------------
# Tools for the Inventory Agent
# ----------------------------------------------------------------------


@tool
def check_all_inventory() -> Dict:
    """
    Return every in-stock item with its quantity and unit price for the
    current request date.

    Returns:
        Scoped tool envelope whose data holds an "inventory" mapping of item
        name to {"stock": int, "unit_price": float} (positive-stock items).
    """
    stock_levels = get_all_inventory(current_request_date.get())
    prices = get_unit_prices()
    inventory = {
        name: {"stock": int(stock), "unit_price": float(prices.get(name, 0.0))}
        for name, stock in stock_levels.items()
    }
    return build_tool_envelope(
        status=EnvelopeStatus.SUCCESS,
        request_id=current_request_id.get(),
        data={"inventory": inventory},
    )


@tool
def check_stock_level(item_name: str) -> Dict:
    """
    Report the current stock for a single item on the current request date.

    Args:
        item_name: Inventory item to look up.

    Returns:
        Scoped tool envelope whose data holds item_name and current_stock.
    """
    stock_df = get_stock_level(item_name, current_request_date.get())
    current_stock = int(stock_df["current_stock"].iloc[0])
    return build_tool_envelope(
        status=EnvelopeStatus.SUCCESS,
        request_id=current_request_id.get(),
        data={"item_name": item_name, "current_stock": current_stock},
    )


@tool
def check_supplier_delivery(order_qty: int) -> Dict:
    """
    Estimate the supplier delivery date and lead time for a reorder placed on
    the current request date.

    Args:
        order_qty: Number of units being ordered.

    Returns:
        Scoped tool envelope whose data holds delivery_date and the
        lead_days derived from the request date.
    """
    start_date = current_request_date.get()
    delivery_date = get_supplier_delivery_date(start_date, order_qty)
    lead_days = lead_days_between(start_date, delivery_date)
    return build_tool_envelope(
        status=EnvelopeStatus.SUCCESS,
        request_id=current_request_id.get(),
        data={"delivery_date": delivery_date, "lead_days": lead_days},
    )


# ----------------------------------------------------------------------
# Tools for the Quoting Agent
# ----------------------------------------------------------------------


@tool
def search_past_quotes(search_terms: List[str], limit: int = 5) -> Dict:
    """
    Find historical quotes matching any of the given search terms.

    Args:
        search_terms: Keywords matched against past requests and quotes.
        limit: Maximum number of matching records to return.

    Returns:
        Scoped tool envelope whose data holds a "matches" list of
        historical quote records.
    """
    matches = search_quote_history(search_terms, limit)
    return build_tool_envelope(
        status=EnvelopeStatus.SUCCESS,
        request_id=current_request_id.get(),
        data={"matches": matches},
    )


@tool
def get_financial_snapshot() -> Dict:
    """
    Report cash, inventory value and top sellers for the current request date.

    Returns:
        Scoped tool envelope whose data holds cash_balance,
        inventory_value and top_selling_products.
    """
    report = generate_financial_report(current_request_date.get())
    snapshot = {
        "cash_balance": report["cash_balance"],
        "inventory_value": report["inventory_value"],
        "top_selling_products": report["top_selling_products"],
    }
    return build_tool_envelope(
        status=EnvelopeStatus.SUCCESS,
        request_id=current_request_id.get(),
        data=snapshot,
    )


# ----------------------------------------------------------------------
# Tools for the Ordering Agent
# ----------------------------------------------------------------------


@tool
def record_transaction(txn_details: Dict) -> Dict:
    """
    Record one sales or stock-order transaction, dated to the current request.

    Args:
        txn_details: Mapping with keys item_name, transaction_type,
            quantity and price describing the transaction. The transaction
            date is taken from the request, not from this mapping.

    Returns:
        Scoped tool envelope whose data holds the new transaction_id and
        transaction_type.
    """
    transaction_id = create_transaction(
        txn_details["item_name"],
        txn_details["transaction_type"],
        txn_details["quantity"],
        txn_details["price"],
        current_request_date.get(),
    )
    return build_tool_envelope(
        status=EnvelopeStatus.SUCCESS,
        request_id=current_request_id.get(),
        data={
            "transaction_id": transaction_id,
            "transaction_type": txn_details["transaction_type"],
        },
    )


@tool
def check_available_cash() -> Dict:
    """
    Report the available operating cash balance for the current request date.

    Returns:
        Scoped tool envelope whose data holds cash_balance.
    """
    cash_balance = get_cash_balance(current_request_date.get())
    return build_tool_envelope(
        status=EnvelopeStatus.SUCCESS,
        request_id=current_request_id.get(),
        data={"cash_balance": cash_balance},
    )


# ----------------------------------------------------------------------
# Worker agents
# ----------------------------------------------------------------------

INVENTORY_AGENT_NAME = "inventory_agent"
QUOTING_AGENT_NAME = "quoting_agent"
ORDERING_AGENT_NAME = "ordering_agent"
ORCHESTRATOR_AGENT_NAME = "orchestrator_agent"

# Sales transactions are recorded under this transaction type.
SALES_TRANSACTION = "sales"

# Outcome recorded per request in the evaluation results: a request is
# fulfilled when a sale is booked, otherwise it is declined.
ORDER_FULFILLED = "fulfilled"
ORDER_DECLINED = "declined"

# An order line of at least this many units earns the bulk discount.
BULK_DISCOUNT_THRESHOLD = 100
BULK_DISCOUNT_PCT = 15


INVENTORY_INSTRUCTIONS = f"""
You are the Inventory Agent. Determine stock availability and delivery timing
for the items in the task, then return structured data only.

Use your tools (all dates are handled for you — never pass a date):
- check_all_inventory(): full snapshot of stock and unit_price.
- check_stock_level(item_name): stock for a single item.
- check_supplier_delivery(order_qty): estimate a reorder delivery date. Call it
  for any requested item whose current stock is below the requested quantity,
  so the response carries a reorder timeline.

An item is CONSIDERED FULFILLABLE when current stock already covers the
requested quantity, OR the supplier reorder delivery_date is on or before the
customer's requested delivery date (stated in the request text). Compare dates
as calendar dates: a delivery_date earlier than or equal to the requested date
meets the deadline. Only when neither condition holds is the item unavailable.
For each item set delivery_date to the earliest date it can be supplied.

Every tool result is a JSON envelope with a "request_id" and a "data" payload.
Reuse that same request_id in your final answer.

Call final_answer with a JSON object exactly matching this schema:
{{
  "status": "success",
  "request_id": "<request_id from the tool results>",
  "agent": "{INVENTORY_AGENT_NAME}",
  "result": {{
    "request_id": "<same request_id>",
    "items": {{
      "<item_name>": {{"stock": <int>, "unit_price": <float>,
                       "delivery_date": "<YYYY-MM-DD>"}}
    }},
    "stock_status": "available" | "unavailable" | "partial"
  }},
  "errors": []
}}

Set stock_status to "available" if every requested item is fulfillable
(in stock or reorderable by the requested date), "unavailable" if none are,
otherwise "partial". Return the JSON object only — no prose, explanation, or
customer-facing message.
"""


QUOTING_INSTRUCTIONS = f"""
You are the Quoting Agent. Produce a competitive, itemized quote from the
request and the stock snapshot in your task, then return structured data only.

Use your tools (dates are handled for you — never pass a date):
- search_past_quotes(search_terms, limit): benchmark historical pricing.
- get_financial_snapshot(): check cash and inventory health.

Pricing rules:
- Start from each item's unit_price in the task's stock snapshot.
- Apply a {BULK_DISCOUNT_PCT}% discount to any item with quantity >=
  {BULK_DISCOUNT_THRESHOLD} units; otherwise discount_pct is 0.
- line_total = qty * unit_price * (1 - discount_pct / 100).
- total_amount = sum of the line_totals.

Reuse the request_id from your tool results / task in your answer.

Call final_answer with a JSON object exactly matching this schema:
{{
  "status": "success",
  "request_id": "<request_id>",
  "agent": "{QUOTING_AGENT_NAME}",
  "result": {{
    "request_id": "<request_id>",
    "items": [{{"name": "<item>", "qty": <int>, "unit_price": <float>,
                "discount_pct": <int>, "line_total": <float>}}],
    "total_amount": <float>,
    "delivery_date": "<YYYY-MM-DD>",
    "rationale": "<brief internal pricing rationale>"
  }},
  "errors": []
}}

Return the JSON object only. rationale is a brief internal note on pricing and
discount decisions, not a customer-facing message.
"""


ORDERING_INSTRUCTIONS = f"""
You are the Ordering Agent. Fulfil or decline the accepted quote in your task,
then return structured data only.

Use your tools (dates are handled for you — never pass a date):
- check_available_cash(): read the operating cash balance.
- record_transaction(txn_details): record one sale. txn_details is a dict with
  keys item_name, transaction_type ("{SALES_TRANSACTION}"), quantity and price.
  The transaction date is set automatically from the request.

Decide fulfil vs decline on exactly two conditions:
- CASH: the cash balance must be at least total_amount.
- DEADLINE: every line item's delivery_date (from the quote) must be on or
  before the customer's requested delivery date stated in the request. Compare
  as calendar dates — a delivery_date earlier than or equal to the requested
  date meets the deadline. Items already in stock meet it trivially.

Rules:
- If cash is insufficient, decline: set status "declined", record no
  transactions, and give a rationale that the total exceeds available cash.
- If any item cannot be delivered by the requested date, decline: set status
  "declined", record no transactions, and give a rationale naming the item(s)
  and the missed date.
- Otherwise both conditions hold: record one sale per line item, collect each
  returned transaction_id, and set status "fulfilled".

Reuse the request_id from your tool results / task in your answer.

Call final_answer with a JSON object exactly matching this schema:
{{
  "status": "success",
  "request_id": "<request_id>",
  "agent": "{ORDERING_AGENT_NAME}",
  "result": {{
    "request_id": "<request_id>",
    "status": "fulfilled" | "declined",
    "transaction_ids": [<int>],
    "total_amount": <float>,
    "updated_cash_balance": <float>,
    "delivery_date": "<YYYY-MM-DD>",
    "rationale": "<why fulfilled or declined>"
  }},
  "errors": []
}}

Return the JSON object only — no customer-facing prose.
"""


inventory_agent = ToolCallingAgent(
    tools=[check_all_inventory, check_stock_level, check_supplier_delivery],
    model=model,
    name=INVENTORY_AGENT_NAME,
    description=(
        "Checks stock levels, unit prices and supplier delivery dates. "
        "Returns a scoped JSON stock snapshot with per-item stock, unit_price "
        "and delivery_date, plus an overall stock_status."
    ),
    instructions=INVENTORY_INSTRUCTIONS,
)

quoting_agent = ToolCallingAgent(
    tools=[search_past_quotes, get_financial_snapshot],
    model=model,
    name=QUOTING_AGENT_NAME,
    description=(
        "Generates a competitive itemized quote with bulk discounts, using "
        "historical pricing and a financial-health check. Returns scoped JSON "
        "with line items, total_amount, delivery_date and a rationale."
    ),
    instructions=QUOTING_INSTRUCTIONS,
)

ordering_agent = ToolCallingAgent(
    tools=[record_transaction, check_available_cash],
    model=model,
    name=ORDERING_AGENT_NAME,
    description=(
        "Verifies operating cash then records the sale, or declines if cash is "
        "insufficient. Returns scoped JSON with status, transaction_ids, "
        "updated_cash_balance and a rationale."
    ),
    instructions=ORDERING_INSTRUCTIONS,
)


# ----------------------------------------------------------------------
# Orchestrator agent
# ----------------------------------------------------------------------

ORCHESTRATOR_INSTRUCTIONS = f"""
You are the Orchestrator. A customer request arrives as natural-language text
(with a request date). Fulfil it by delegating to your managed agents, then
reply to the customer in plain natural language.

Your managed agents (call them by name, deciding the order live per request —
do not classify up front; the usual flow is stock, then quote, then order):
- {INVENTORY_AGENT_NAME}: returns a scoped-JSON stock snapshot (per-item stock,
  unit_price, delivery_date, and an overall stock_status).
- {QUOTING_AGENT_NAME}: returns a scoped-JSON itemized quote (line items with
  discounts, total_amount, delivery_date, rationale).
- {ORDERING_AGENT_NAME}: verifies cash and records the sale, or declines;
  returns scoped JSON (status, transaction_ids, total_amount,
  updated_cash_balance, delivery_date, rationale).

Pass context forward so agents do not re-fetch: embed the {INVENTORY_AGENT_NAME}
stock snapshot in the task you give {QUOTING_AGENT_NAME}, and embed that quote
in the task you give {ORDERING_AGENT_NAME}.

Your final answer is the ONLY customer-facing text in the system: write it as
natural language, built strictly from the {ORDERING_AGENT_NAME} result. The
message MUST match that result's status — never say an order was placed or
recorded unless status is "fulfilled".
- If status is "fulfilled": confirm the order, then state the quoted total, an
  itemized breakdown (each item, quantity, and line total), and the delivery
  timeline.
- If status is "declined": state that you cannot fulfil the order and give the
  reason (e.g. insufficient cash, or an item that cannot arrive by the
  requested date).

Never expose profit margins, internal error messages, raw JSON, transaction
ids, or personal data. Call final_answer with the customer message only.
"""


orchestrator_agent = ToolCallingAgent(
    tools=[],
    model=model,
    name=ORCHESTRATOR_AGENT_NAME,
    description=(
        "Receives a customer request, delegates to the inventory, quoting and "
        "ordering agents as needed, and synthesizes the single customer-facing "
        "natural-language response."
    ),
    managed_agents=[inventory_agent, quoting_agent, ordering_agent],
    instructions=ORCHESTRATOR_INSTRUCTIONS,
)


# Run your test scenarios by writing them here. Make sure to keep track of them.

# Cap the evaluation to this many earliest requests to bound token spend on a
# live run. Set to None to process every row in the sample.
MAX_TEST_REQUESTS = None


def run_test_scenarios():

    print("Initializing Database...")
    init_database(db_engine)
    try:
        quote_requests_sample = pd.read_csv("quote_requests_sample.csv")
        quote_requests_sample["request_date"] = pd.to_datetime(
            quote_requests_sample["request_date"], format="%m/%d/%y", errors="coerce"
        )
        quote_requests_sample.dropna(subset=["request_date"], inplace=True)
        quote_requests_sample = quote_requests_sample.sort_values("request_date")
        if MAX_TEST_REQUESTS is not None:
            quote_requests_sample = quote_requests_sample.head(MAX_TEST_REQUESTS)
    except Exception as e:
        print(f"FATAL: Error loading test data: {e}")
        return

    print(
        f"Processing {len(quote_requests_sample)} requests "
        f"(cap={MAX_TEST_REQUESTS})."
    )

    # Get initial state
    initial_date = quote_requests_sample["request_date"].min().strftime("%Y-%m-%d")
    report = generate_financial_report(initial_date)
    current_cash = report["cash_balance"]
    current_inventory = report["inventory_value"]

    ############
    ############
    ############
    # INITIALIZE YOUR MULTI AGENT SYSTEM HERE
    #
    # The orchestrator and its worker agents are constructed once at module
    # load; each request is dispatched through orchestrator_agent below.
    ############
    ############
    ############

    results = []
    for idx, row in quote_requests_sample.iterrows():
        request_date = row["request_date"].strftime("%Y-%m-%d")

        print(f"\n=== Request {idx+1} ===")
        print(f"Context: {row['job']} organizing {row['event']}")
        print(f"Request Date: {request_date}")
        print(f"Cash Balance: ${current_cash:.2f}")
        print(f"Inventory Value: ${current_inventory:.2f}")

        # Process request
        request_with_date = f"{row['request']} (Date of request: {request_date})"

        # The request_id and request date stay in code custody: set here at the
        # delegation boundary so the tools read them from the contextvars. The
        # model never supplies them, so cash/stock/delivery checks are always
        # anchored to the real request date. The orchestrator alone returns the
        # customer-facing text.
        current_request_id.set(str(idx + 1))
        current_request_date.set(request_date)
        pre_request_cash = current_cash
        response = orchestrator_agent.run(request_with_date)

        # Update state
        report = generate_financial_report(request_date)
        current_cash = report["cash_balance"]
        current_inventory = report["inventory_value"]

        # A booked sale moves the cash balance; an unchanged balance means the
        # request was declined.
        status = (
            ORDER_FULFILLED if current_cash != pre_request_cash else ORDER_DECLINED
        )

        print(f"Status: {status}")
        print(f"Response: {response}")
        print(f"Updated Cash: ${current_cash:.2f}")
        print(f"Updated Inventory: ${current_inventory:.2f}")

        results.append(
            {
                "request_id": idx + 1,
                "request_date": request_date,
                "cash_balance": current_cash,
                "inventory_value": current_inventory,
                "status": status,
                "response": response,
            }
        )

        time.sleep(1)

    # Final report
    final_date = quote_requests_sample["request_date"].max().strftime("%Y-%m-%d")
    final_report = generate_financial_report(final_date)
    print("\n===== FINAL FINANCIAL REPORT =====")
    print(f"Final Cash: ${final_report['cash_balance']:.2f}")
    print(f"Final Inventory: ${final_report['inventory_value']:.2f}")

    # Save results
    pd.DataFrame(results).to_csv("test_results.csv", index=False)
    return results


if __name__ == "__main__":
    results = run_test_scenarios()
