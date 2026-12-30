# Customer and Billing Application

A terminal application for customers, products, orders, invoices and payments.
Python, Psycopg 3 and PostgreSQL, with plain SQL.

## Setup

1. Make sure PostgreSQL is running and the database `customer_db` exists.
2. Install the adapter: `python3 -m pip install "psycopg[binary]"`
3. In `basicstuff.py`, set your password in `DB_CONFIG`.
4. Run: `python3 basicstuff.py`

Tables are created on startup. Columns `phone`, `address`, `active` and
`created_at` are added to an existing `customers` table; its rows are kept.

## Using it

The program registers customers, lists them and offers a name lookup.
Press ENTER at each prompt to move on to the billing menu.

A typical billing run:

1. Add products (option 1), or load demo data (option 10).
2. Create an order (3) and add items (4). Demo data already includes a draft order.
3. Confirm the order (5). Names, prices and tax rates are now fixed.
4. Generate the invoice (6).
5. Record one or more payments (8), then view the invoice (7).

## Rules

- Customer names are unique (ignoring case). So are non-empty email addresses.
- Only draft orders can be changed. Each order has at most one invoice.
- Product currency must match order currency.
- Discounts are amounts, applied before tax. Tax rates are fractions (0.18 = 18%).
- Payments cannot exceed the balance, and each reference can be used once.
