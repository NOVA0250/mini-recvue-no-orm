from __future__ import annotations

import logging
import psycopg
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional
from uuid import uuid4


# ==========================================
# 1. LOGGING
# ==========================================

logging.basicConfig(
    level=logging.DEBUG,
    format="%(levelname)s [%(name)s]: %(message)s"
)

logger = logging.getLogger("CustApp")


# ==========================================
# 2. DATABASE CONFIGURATION
# ==========================================

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "customer_db",
    "user": "postgres",
    "password": "YOUR_POSTGRES_PASSWORD"
}


# ==========================================
# 3. DATABASE CONNECTION
# ==========================================

def get_connection():

    return psycopg.connect(**DB_CONFIG)


# ==========================================
# 4. CREATE DATABASE TABLE
# ==========================================

def create_table():

    with get_connection() as conn:

        with conn.cursor() as cur:

            cur.execute("""
                CREATE TABLE IF NOT EXISTS customers (

                    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

                    name VARCHAR(100) NOT NULL,

                    email VARCHAR(255) NOT NULL,

                    age INTEGER NOT NULL CHECK (age >= 0),

                    name_key VARCHAR(100) UNIQUE NOT NULL

                )
            """)

    logger.debug("CUSTOMER TABLE READY")


# ==========================================
# 5. CUSTOMER CLASS
# ==========================================

class Customer:

    def __init__(
        self, name: str, email: str, age: int,
        phone: str = "", address: str = ""
    ) -> None:

        self.name = name
        self.email = email
        self.age = age
        self.phone = phone
        self.address = address

        logger.debug(f"OBJECT CREATED → {name}")

    def __str__(self) -> str:

        return f"Customer({self.name!r}, {self.email!r}, {self.age})"

    def summary(self) -> str:

        return f"{self.name} is {self.age}, reachable at {self.email}"


# ==========================================
# 6. SAVE CUSTOMER INTO POSTGRESQL
# ==========================================

def save_customer(customer: Customer) -> bool:

    with get_connection() as conn:

        with conn.cursor() as cur:

            cur.execute("""

                INSERT INTO customers
                (name, email, age, name_key, phone, address)

                VALUES (%s, %s, %s, %s, %s, %s)

                ON CONFLICT (name_key) DO NOTHING

                RETURNING id

            """, (
                customer.name,
                customer.email,
                customer.age,
                customer.name.casefold(),
                customer.phone or None,
                customer.address or None
            ))

            result = cur.fetchone()

            return result is not None


# ==========================================
# 7. RETRIEVE CUSTOMER FROM POSTGRESQL
# ==========================================

def find_customer(name: str) -> Optional[Customer]:

    with get_connection() as conn:

        with conn.cursor() as cur:

            cur.execute("""

                SELECT name, email, age,
                       COALESCE(phone, ''), COALESCE(address, '')

                FROM customers

                WHERE name_key = %s

            """, (name.casefold(),))

            row = cur.fetchone()

            if row is not None:

                return Customer(*row)

            return None


# ==========================================
# 8. DISPLAY ALL CUSTOMERS
# ==========================================

def display_customers():

    with get_connection() as conn:

        with conn.cursor() as cur:

            cur.execute("""

                SELECT id, name, email, age, phone, active

                FROM customers

                ORDER BY id

            """)

            rows = cur.fetchall()

            if not rows:

                print("No customers registered.")
                return

            for row in rows:

                customer_id, name, email, age, phone, active = row

                customer = Customer(name, email, age)

                print(f"Database ID: {customer_id}")
                print(customer)
                print(f"Phone: {phone or '-'} | Active: {active}")
                print("-" * 35)


# ==========================================
# 9. COLLECT CUSTOMER INPUT
# ==========================================

def get_customer_input(name: str) -> Customer:

    email = input("Email: ").strip()

    while True:

        try:

            age = int(input("Age: ").strip())

            if age < 0:
                raise ValueError

            break

        except ValueError:

            print("Invalid age. Enter a non-negative whole number.")

    phone = input("Phone (optional): ").strip()
    address = input("Address (optional): ").strip()

    logger.debug(f"INPUT → {name}, {email}, {age}")

    return Customer(name, email, age, phone, address)


# ==========================================
# 10. BILLING TABLES
# ==========================================

BILLING_SCHEMA = [
    # Extends the existing customers table. Existing rows are kept.
    "ALTER TABLE customers ADD COLUMN IF NOT EXISTS phone VARCHAR(30)",
    "ALTER TABLE customers ADD COLUMN IF NOT EXISTS address VARCHAR(500)",
    """ALTER TABLE customers
       ADD COLUMN IF NOT EXISTS active BOOLEAN NOT NULL DEFAULT TRUE""",
    """ALTER TABLE customers
       ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now()""",

    """CREATE TABLE IF NOT EXISTS products (
        id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        sku VARCHAR(64) UNIQUE NOT NULL,
        name VARCHAR(160) NOT NULL,
        unit_price NUMERIC(12,2) NOT NULL CHECK (unit_price > 0),
        currency VARCHAR(3) NOT NULL DEFAULT 'INR',
        tax_rate NUMERIC(5,4) NOT NULL DEFAULT 0
            CHECK (tax_rate >= 0 AND tax_rate <= 1),
        active BOOLEAN NOT NULL DEFAULT TRUE
    )""",

    """CREATE TABLE IF NOT EXISTS orders (
        id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        order_number VARCHAR(40) UNIQUE NOT NULL,
        customer_id INTEGER NOT NULL REFERENCES customers(id),
        currency VARCHAR(3) NOT NULL DEFAULT 'INR',
        status VARCHAR(20) NOT NULL DEFAULT 'draft'
            CHECK (status IN ('draft', 'confirmed')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""",

    """CREATE TABLE IF NOT EXISTS order_items (
        id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
        product_id INTEGER NOT NULL REFERENCES products(id),
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        discount_amount NUMERIC(12,2) NOT NULL DEFAULT 0
            CHECK (discount_amount >= 0),
        product_name_snapshot VARCHAR(160),
        sku_snapshot VARCHAR(64),
        unit_price_snapshot NUMERIC(12,2),
        tax_rate_snapshot NUMERIC(5,4)
    )""",

    """CREATE TABLE IF NOT EXISTS invoices (
        id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        invoice_number VARCHAR(40) UNIQUE NOT NULL,
        order_id INTEGER UNIQUE NOT NULL REFERENCES orders(id),
        currency VARCHAR(3) NOT NULL,
        subtotal NUMERIC(12,2) NOT NULL CHECK (subtotal >= 0),
        discount_total NUMERIC(12,2) NOT NULL CHECK (discount_total >= 0),
        tax_total NUMERIC(12,2) NOT NULL CHECK (tax_total >= 0),
        grand_total NUMERIC(12,2) NOT NULL CHECK (grand_total >= 0),
        status VARCHAR(20) NOT NULL DEFAULT 'issued',
        issued_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""",

    """CREATE TABLE IF NOT EXISTS invoice_items (
        id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        invoice_id INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
        description_snapshot VARCHAR(230) NOT NULL,
        quantity INTEGER NOT NULL,
        unit_price NUMERIC(12,2) NOT NULL,
        discount_amount NUMERIC(12,2) NOT NULL,
        tax_rate NUMERIC(5,4) NOT NULL,
        tax_amount NUMERIC(12,2) NOT NULL,
        line_total NUMERIC(12,2) NOT NULL
    )""",

    """CREATE TABLE IF NOT EXISTS payments (
        id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        invoice_id INTEGER NOT NULL REFERENCES invoices(id),
        amount NUMERIC(12,2) NOT NULL CHECK (amount > 0),
        method VARCHAR(30) NOT NULL,
        reference VARCHAR(100) UNIQUE NOT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'succeeded',
        paid_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""",
]


def create_billing_tables():

    with get_connection() as conn:

        with conn.cursor() as cur:

            for statement in BILLING_SCHEMA:
                cur.execute(statement)

    # One customer per email address (ignoring case). Run separately so that
    # old duplicate rows produce a warning instead of stopping the program.
    try:
        with get_connection() as conn:
            conn.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS uq_customers_email
                ON customers (lower(email)) WHERE email <> ''
            """)
    except psycopg.errors.UniqueViolation:
        logger.warning(
            "Duplicate emails already exist; email uniqueness is not enforced."
        )

    logger.debug("BILLING TABLES READY")


# ==========================================
# 11. MONEY HELPERS
# ==========================================

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
LIMIT = Decimal("10000000000")   # NUMERIC(12,2) holds values below this


def money(value: Decimal) -> Decimal:

    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def check_currency(currency: str) -> str:

    if len(currency) != 3 or not currency.isalpha():
        raise ValueError("Currency must be a 3-letter code, e.g. INR")

    return currency.upper()


# ==========================================
# 12. PRODUCTS
# ==========================================

def add_product(
    sku: str, name: str, price: Decimal,
    tax_rate: Decimal = Decimal("0"), currency: str = "INR"
) -> int:

    if not sku or not name:
        raise ValueError("SKU and product name are required")

    price = money(price)

    if price <= ZERO:
        raise ValueError("Unit price must be greater than zero")

    if tax_rate < 0 or tax_rate > 1:
        raise ValueError("Tax rate must be between 0 and 1 (0.18 means 18%)")

    currency = check_currency(currency)

    with get_connection() as conn:

        row = conn.execute("""
            INSERT INTO products (sku, name, unit_price, currency, tax_rate)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (sku) DO NOTHING
            RETURNING id
        """, (sku.upper(), name, price, currency, tax_rate)).fetchone()

        if row is None:
            raise ValueError("A product with this SKU already exists")

        return row[0]


def display_products():

    with get_connection() as conn:

        rows = conn.execute("""
            SELECT id, sku, name, unit_price, currency, tax_rate, active
            FROM products ORDER BY id
        """).fetchall()

    if not rows:
        print("No products added.")

    for product_id, sku, name, price, currency, tax_rate, active in rows:
        print(
            f"{product_id}  {sku}  {name}  {price} {currency}  "
            f"tax={tax_rate}  active={active}"
        )


# ==========================================
# 13. ORDERS
# ==========================================

def create_order(customer_id: int, currency: str = "INR") -> tuple[int, str]:

    currency = check_currency(currency)
    number = f"ORD-{uuid4().hex[:12].upper()}"

    with get_connection() as conn:

        row = conn.execute(
            "SELECT active FROM customers WHERE id = %s", (customer_id,)
        ).fetchone()

        if row is None or not row[0]:
            raise ValueError("Active customer not found")

        order_id = conn.execute("""
            INSERT INTO orders (order_number, customer_id, currency)
            VALUES (%s, %s, %s)
            RETURNING id
        """, (number, customer_id, currency)).fetchone()[0]

        return order_id, number


def add_order_item(
    order_id: int, product_id: int, quantity: int, discount: Decimal = ZERO
) -> int:

    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero")

    discount = money(discount)

    if discount < ZERO:
        raise ValueError("Discount cannot be negative")

    with get_connection() as conn:

        # FOR UPDATE: nobody can confirm this order while we are adding to it
        order = conn.execute(
            "SELECT status, currency FROM orders WHERE id = %s FOR UPDATE",
            (order_id,)
        ).fetchone()

        if order is None or order[0] != "draft":
            raise ValueError("Draft order not found")

        product = conn.execute(
            "SELECT active, currency FROM products WHERE id = %s",
            (product_id,)
        ).fetchone()

        if product is None or not product[0]:
            raise ValueError("Active product not found")

        if product[1] != order[1]:
            raise ValueError("Product currency must match order currency")

        return conn.execute("""
            INSERT INTO order_items
            (order_id, product_id, quantity, discount_amount)
            VALUES (%s, %s, %s, %s)
            RETURNING id
        """, (order_id, product_id, quantity, discount)).fetchone()[0]


def confirm_order(order_id: int) -> str:

    with get_connection() as conn:

        order = conn.execute("""
            SELECT o.status, o.currency, o.order_number, c.active
            FROM orders o JOIN customers c ON c.id = o.customer_id
            WHERE o.id = %s
            FOR UPDATE OF o
        """, (order_id,)).fetchone()

        if order is None:
            raise ValueError("Order not found")

        status, currency, number, customer_active = order

        if status != "draft":
            raise ValueError("Only draft orders can be confirmed")

        if not customer_active:
            raise ValueError("Order customer is not active")

        items = conn.execute("""
            SELECT i.id, i.quantity, i.discount_amount, p.name, p.sku,
                   p.unit_price, p.tax_rate, p.currency, p.active
            FROM order_items i JOIN products p ON p.id = i.product_id
            WHERE i.order_id = %s
            ORDER BY i.id
        """, (order_id,)).fetchall()

        if not items:
            raise ValueError("Cannot confirm an empty order")

        for (item_id, quantity, discount, name, sku,
             price, tax_rate, product_currency, active) in items:

            if not active:
                raise ValueError(f"Product {sku} is inactive")

            if product_currency != currency:
                raise ValueError("Product currency must match order currency")

            if discount > money(price * quantity):
                raise ValueError(f"Discount exceeds line total for {sku}")

            # Freeze today's details so later price changes do not apply
            conn.execute("""
                UPDATE order_items
                SET product_name_snapshot = %s, sku_snapshot = %s,
                    unit_price_snapshot = %s, tax_rate_snapshot = %s
                WHERE id = %s
            """, (name, sku, price, tax_rate, item_id))

        conn.execute(
            "UPDATE orders SET status = 'confirmed' WHERE id = %s",
            (order_id,)
        )

        return number


# ==========================================
# 14. INVOICES
# ==========================================

def generate_invoice(order_id: int) -> int:

    with get_connection() as conn:

        order = conn.execute(
            "SELECT status, currency FROM orders WHERE id = %s FOR UPDATE",
            (order_id,)
        ).fetchone()

        if order is None:
            raise ValueError("Order not found")

        # Asking twice returns the same invoice
        existing = conn.execute(
            "SELECT id FROM invoices WHERE order_id = %s", (order_id,)
        ).fetchone()

        if existing:
            return existing[0]

        if order[0] != "confirmed":
            raise ValueError("Confirm the order before generating an invoice")

        items = conn.execute("""
            SELECT product_name_snapshot, sku_snapshot, quantity,
                   unit_price_snapshot, discount_amount, tax_rate_snapshot
            FROM order_items WHERE order_id = %s ORDER BY id
        """, (order_id,)).fetchall()

        subtotal = discount_total = tax_total = ZERO
        lines = []

        for name, sku, quantity, price, discount, tax_rate in items:

            gross = money(price * quantity)
            taxable = gross - discount
            tax = money(taxable * tax_rate)

            subtotal += gross
            discount_total += discount
            tax_total += tax

            lines.append((
                f"{name} ({sku})", quantity, price, discount,
                tax_rate, tax, taxable + tax
            ))

        invoice_id = conn.execute("""
            INSERT INTO invoices
            (invoice_number, order_id, currency, subtotal,
             discount_total, tax_total, grand_total)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (
            f"INV-{uuid4().hex[:12].upper()}", order_id, order[1], subtotal,
            discount_total, tax_total, subtotal - discount_total + tax_total
        )).fetchone()[0]

        for line in lines:
            conn.execute("""
                INSERT INTO invoice_items
                (invoice_id, description_snapshot, quantity, unit_price,
                 discount_amount, tax_rate, tax_amount, line_total)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (invoice_id, *line))

        return invoice_id


def paid_total(conn, invoice_id: int) -> Decimal:

    return conn.execute("""
        SELECT COALESCE(SUM(amount), 0.00) FROM payments
        WHERE invoice_id = %s AND status = 'succeeded'
    """, (invoice_id,)).fetchone()[0]


def show_invoice(invoice_id: int):

    with get_connection() as conn:

        invoice = conn.execute("""
            SELECT invoice_number, currency, subtotal, discount_total,
                   tax_total, grand_total
            FROM invoices WHERE id = %s
        """, (invoice_id,)).fetchone()

        if invoice is None:
            raise ValueError("Invoice not found")

        lines = conn.execute("""
            SELECT description_snapshot, quantity, unit_price,
                   tax_amount, line_total
            FROM invoice_items WHERE invoice_id = %s ORDER BY id
        """, (invoice_id,)).fetchall()

        paid = paid_total(conn, invoice_id)

    number, currency, subtotal, discount, tax, total = invoice
    balance = total - paid

    if balance == ZERO:
        status = "PAID"
    elif paid == ZERO:
        status = "UNPAID"
    else:
        status = "PARTIALLY_PAID"

    print(f"\nInvoice {number}")
    print(
        f"Subtotal: {subtotal} | Discount: {discount} | "
        f"Tax: {tax} | Total: {total} {currency}"
    )

    for description, quantity, price, tax_amount, line_total in lines:
        print(
            f"- {description}: {quantity} x {price}; "
            f"tax={tax_amount}; total={line_total}"
        )

    print(f"Payment: {status} | Paid: {paid} | Balance: {balance}")


# ==========================================
# 15. PAYMENTS
# ==========================================

def record_payment(
    invoice_id: int, amount: Decimal, method: str, reference: str
) -> int:

    amount = money(amount)

    if amount <= ZERO:
        raise ValueError("Payment must be greater than zero")

    if not method or not reference:
        raise ValueError("Payment method and unique reference are required")

    with get_connection() as conn:

        # FOR UPDATE: two payments cannot both use the same balance
        invoice = conn.execute(
            "SELECT grand_total, currency FROM invoices "
            "WHERE id = %s FOR UPDATE",
            (invoice_id,)
        ).fetchone()

        if invoice is None:
            raise ValueError("Invoice not found")

        outstanding = invoice[0] - paid_total(conn, invoice_id)

        if amount > outstanding:
            raise ValueError(
                f"Payment exceeds outstanding balance "
                f"({outstanding} {invoice[1]})"
            )

        row = conn.execute("""
            INSERT INTO payments (invoice_id, amount, method, reference)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (reference) DO NOTHING
            RETURNING id
        """, (invoice_id, amount, method.lower(), reference)).fetchone()

        if row is None:
            raise ValueError("This payment reference has already been used")

        return row[0]


# ==========================================
# 16. DEMO DATA
# ==========================================

def seed_demo_data():

    email = "asha.sharma@example.test"

    # One transaction: either all demo records are created or none
    with get_connection() as conn:

        row = conn.execute("""
            INSERT INTO customers
            (name, email, age, name_key, phone, address)
            VALUES ('Asha Sharma', %s, 30, 'asha sharma',
                    '9000000001', 'Hyderabad')
            ON CONFLICT DO NOTHING
            RETURNING id
        """, (email,)).fetchone()

        if row is None:
            print("Demo customer (same name or email) already exists.")
            return

        customer_id = row[0]

        order_id = conn.execute("""
            INSERT INTO orders (order_number, customer_id)
            VALUES (%s, %s) RETURNING id
        """, (f"ORD-{uuid4().hex[:12].upper()}", customer_id)).fetchone()[0]

        for sku, name, price, quantity, discount in [
            ("KB-100", "Mechanical Keyboard", "2500.00", 2, "100.00"),
            ("MS-200", "Wireless Mouse", "1200.00", 1, "0.00"),
        ]:
            conn.execute("""
                INSERT INTO products (sku, name, unit_price, tax_rate)
                VALUES (%s, %s, %s, 0.18)
                ON CONFLICT (sku) DO NOTHING
            """, (sku, name, Decimal(price)))

            product_id = conn.execute(
                "SELECT id FROM products WHERE sku = %s", (sku,)
            ).fetchone()[0]

            conn.execute("""
                INSERT INTO order_items
                (order_id, product_id, quantity, discount_amount)
                VALUES (%s, %s, %s, %s)
            """, (order_id, product_id, quantity, Decimal(discount)))

    print(f"Seeded: customer_id={customer_id}, order_id={order_id}")
    print("Next: confirm the order (option 5).")


# ==========================================
# 17. BILLING INPUT AND MENU
# ==========================================

def ask_int(prompt: str) -> int:

    try:
        return int(input(prompt).strip())
    except ValueError:
        raise ValueError("Enter a whole number") from None


def ask_decimal(prompt: str, default: Optional[str] = None) -> Decimal:

    text = input(prompt).strip() or default or ""

    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValueError("Enter a valid number") from None

    if not value.is_finite() or abs(value) >= LIMIT:
        raise ValueError("Number is out of range")

    return value


MENU = """
===== BILLING MENU =====
1. Add product            6. Generate invoice
2. List products          7. Show invoice
3. Create order           8. Record payment
4. Add item to order      9. List customers
5. Confirm order         10. Load demo data
Press ENTER to exit."""


def billing_menu():

    while True:

        print(MENU)
        choice = input("Choose: ").strip()

        if not choice:
            break

        try:

            if choice == "1":
                product_id = add_product(
                    input("SKU: ").strip(),
                    input("Product name: ").strip(),
                    ask_decimal("Unit price: "),
                    ask_decimal("Tax rate (0.18 = 18%) [0]: ", "0"),
                    input("Currency [INR]: ").strip() or "INR",
                )
                print(f"Product created: id={product_id}")

            elif choice == "2":
                display_products()

            elif choice == "3":
                order_id, number = create_order(
                    ask_int("Customer ID: "),
                    input("Currency [INR]: ").strip() or "INR",
                )
                print(f"Draft order created: id={order_id}, number={number}")

            elif choice == "4":
                item_id = add_order_item(
                    ask_int("Order ID: "),
                    ask_int("Product ID: "),
                    ask_int("Quantity: "),
                    ask_decimal("Discount amount [0]: ", "0"),
                )
                print(f"Order line added: id={item_id}")

            elif choice == "5":
                number = confirm_order(ask_int("Order ID: "))
                print(f"Order confirmed: {number}")

            elif choice == "6":
                invoice_id = generate_invoice(ask_int("Order ID: "))
                print(f"Invoice id={invoice_id}")
                show_invoice(invoice_id)

            elif choice == "7":
                show_invoice(ask_int("Invoice ID: "))

            elif choice == "8":
                payment_id = record_payment(
                    ask_int("Invoice ID: "),
                    ask_decimal("Amount: "),
                    input("Method (cash/upi/card): ").strip(),
                    input("Unique reference: ").strip(),
                )
                print(f"Payment recorded: id={payment_id}")

            elif choice == "9":
                display_customers()

            elif choice == "10":
                seed_demo_data()

            else:
                print("Unknown option.")

        except ValueError as error:
            print(f"Error: {error}")

        except psycopg.Error as error:
            logger.error("DATABASE ERROR: %s", error)
            print("The operation failed. Nothing was saved.")


# ==========================================
# 18. MAIN PROGRAM
# ==========================================

def main():

    try:

        create_table()
        create_billing_tables()

        print("\n===== CUSTOMER REGISTRATION =====")
        print("Press ENTER without a name to finish.\n")

        while True:

            name = input("Customer name: ").strip()

            if not name:
                break

            customer = get_customer_input(name)

            try:

                saved = save_customer(customer)

                if saved:

                    print("Customer saved successfully!\n")

                else:

                    print("Customer already exists!\n")

            except psycopg.errors.UniqueViolation:

                print("That email is already registered.\n")

            except psycopg.Error as error:

                logger.error("DATABASE ERROR: %s", error)
                print("Could not save customer.")

        # DISPLAY ALL CUSTOMERS

        print("\n===== ALL CUSTOMERS =====")

        display_customers()

        # CUSTOMER LOOKUP

        print("\n===== CUSTOMER LOOKUP =====")
        print("Press ENTER without a name to open the billing menu.\n")

        while True:

            search_name = input("Enter customer name: ").strip()

            if not search_name:
                break

            customer = find_customer(search_name)

            if customer is not None:

                print("\nCustomer Found!")
                print(customer)
                print(customer.summary())

            else:

                print("Customer not found.")

        billing_menu()

        print("\nProgram terminated.")

    except psycopg.Error as error:

        logger.exception("DATABASE CONNECTION ERROR: %s", error)


# ==========================================
# 19. PROGRAM ENTRY POINT
# ==========================================

if __name__ == "__main__":

    main()
