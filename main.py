from fastmcp import FastMCP
import pathlib
import sqlite3


DB_PATH = pathlib.Path(__file__).parent / "expanses.db"
CATEGORIES_PATH = pathlib.Path(__file__).parent / "categories.json"
INCOME_SOURCES_PATH = pathlib.Path(__file__).parent / "income_sources.json"
BUDGETS_RULES_PATH = pathlib.Path(__file__).parent / "budgets_rules.json"

mcp = FastMCP("Expense Tracker")

def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
                    CREATE TABLE IF NOT EXISTS expenses(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    subcategory TEXT DEFAULT '',
                    note TEXT DEFAULT ''
                    )
                    """)
        
        conn.execute("""
                CREATE TABLE IF NOT EXISTS income(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    amount REAL NOT NULL,
                    source TEXT NOT NULL,
                    notes TEXT DEFAULT ''
                )
                """)
        
        conn.execute("""
                CREATE TABLE IF NOT EXISTS budgets(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT UNIQUE,
                    monthly_limit REAL
                )
                """)
init_db()


@mcp.tool()
def add_expense(date, amount, category, subcategory="", note=""):
    """
    Adds an new expense entry to the database."""
    with sqlite3.connect(DB_PATH) as c:
        cur = c.execute(
            "INSERT INTO expenses(date, amount, category, subcategory, note) VALUES (?,?,?,?,?)",
            (date, amount, category, subcategory, note)
        )
    return {"status": "ok", "id": cur.lastrowid}


@mcp.tool()
def list_expenses(start_date, end_date):
    """Lists all expenses entries from the database."""
    with sqlite3.connect(DB_PATH) as c:
        cur = c.execute(
            """SELECT id, date, amount, category, subcategory, note 
            FROM expenses 
            WHERE date BETWEEN ? AND ?
            ORDER BY id ASC
            """,
            (start_date, end_date)
        )
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

@mcp.tool()
def summarize(start_date, end_date, category=None):
    """Summarize expenses by category within an inclusive date range."""

    with sqlite3.connect(DB_PATH) as c:
        query = (
            """
            SELECT category, SUM(amount) AS total_amount
            FROM expenses
            WHERE date BETWEEN ? AND ?
            """
        )

        params = [start_date, end_date]

        if category:
            query += " AND category = ?"
            params.append(category)

        query += " GROUP BY category ORDER BY category ASC"

        cur = c.execute(query, params)
        cols = [d[0] for d in cur.description]

        return [dict(zip(cols, r)) for r in cur.fetchall()]
    
@mcp.tool()
def edit_expense(id: int, date=None, amount=None, category=None, subcategory=None, notes=None):
    """Edit an existing expense entry."""

    with sqlite3.connect(DB_PATH) as c:
        updates = []
        params = []

        if date:
            updates.append("date = ?")
            params.append(date)

        if amount:
            updates.append("amount = ?")
            params.append(amount)

        if category:
            updates.append("category = ?")
            params.append(category)

        if subcategory:
            updates.append("subcategory = ?")
            params.append(subcategory)

        if notes:
            updates.append("notes = ?")
            params.append(notes)

        if not updates:
            return {"status": "error", "message": "No fields to update"}

        params.append(id)

        query = f"""
        UPDATE expenses
        SET {', '.join(updates)}
        WHERE id = ?
        """

        c.execute(query, params)

    return {"status": "ok", "message": f"Expense {id} updated"}

@mcp.tool()
def delete_expense(id: int):
    """Delete an expense entry by id."""

    with sqlite3.connect(DB_PATH) as c:
        cur = c.execute("DELETE FROM expenses WHERE id = ?", (id,))
        
        if cur.rowcount == 0:
            return {"status": "error", "message": "Expense not found"}

    return {"status": "ok", "message": f"Expense {id} deleted"}

@mcp.resource("expense://categories",mime_type="application/json")
def categories():
    with open(CATEGORIES_PATH, "r") as f:
        return f.read()

# for Income table..............................................
@mcp.tool()
def add_income(date, amount, source, notes=""):
    """Add an income entry."""

    with sqlite3.connect(DB_PATH) as c:
        cur = c.execute(
            "INSERT INTO income(date, amount, source, notes) VALUES (?,?,?,?)",
            (date, amount, source, notes)
        )

    return {"status": "ok", "id": cur.lastrowid}

@mcp.tool()
def list_income():
    """List all income entries."""

    with sqlite3.connect(DB_PATH) as c:
        cur = c.execute(
            "SELECT id, date, amount, source, notes FROM income ORDER BY id ASC"
        )

        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    
@mcp.resource("income://sources", mime_type="application/json")
def income_sources():
    with open(INCOME_SOURCES_PATH, "r") as f:
        return f.read()

# for budget table..............................................
@mcp.tool()
def set_budget(category, monthly_limit):
    """Set monthly budget for a category."""

    with sqlite3.connect(DB_PATH) as c:
        c.execute("""
        INSERT INTO budgets(category, monthly_limit)
        VALUES (?,?)
        ON CONFLICT(category)
        DO UPDATE SET monthly_limit = excluded.monthly_limit
        """, (category, monthly_limit))

    return {"status": "ok"}

@mcp.tool()
def budget_status(category):
    """Check spending vs budget for a category."""

    with sqlite3.connect(DB_PATH) as c:

        budget = c.execute(
            "SELECT monthly_limit FROM budgets WHERE category=?",
            (category,)
        ).fetchone()

        spent = c.execute(
            "SELECT SUM(amount) FROM expenses WHERE category=?",
            (category,)
        ).fetchone()[0]

        spent = spent or 0
        limit = budget[0] if budget else 0

        return {
            "category": category,
            "budget": limit,
            "spent": spent,
            "remaining": limit - spent
        }
    
@mcp.resource("budgets://rules", mime_type="application/json")
def budget_status_rules():
    with open(BUDGETS_RULES_PATH, "r") as f:
        return f.read()

# Overall financial summary..............................................
@mcp.tool()
def financial_summary():
    """Show total income, expenses, and balance."""

    with sqlite3.connect(DB_PATH) as c:

        income = c.execute(
            "SELECT SUM(amount) FROM income"
        ).fetchone()[0] or 0

        expenses = c.execute(
            "SELECT SUM(amount) FROM expenses"
        ).fetchone()[0] or 0

    return {
        "total_income": income,
        "total_expenses": expenses,
        "balance": income - expenses
    }

if __name__ == "__main__":
    mcp.run()
















# import random
# from fastmcp import FastMCP

# mcp = FastMCP("Demo Server")
                    
# @mcp.tool()
# def roll_dice(n_dice:int=1) -> list[int]:
#     """Rolls n_dice 6-sided dice and reurn the results."""
#     return [random.randint(1,6) for _ in range(n_dice)]

# @mcp.tool()
# def add_numbers(a:int,b:int) -> int:
#     """Adds two numbers together."""
#     return a+b

# if __name__ == "__main__":
#     mcp.run()