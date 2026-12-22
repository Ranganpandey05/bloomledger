"""SQL exercises and a read-only SQLite console."""

from collections import Counter
import sys
import sqlite3
from build import DB, build

TASKS = [
    (
        "Count accepted orders. Return one number.",
        "SELECT COUNT(*) FROM orders;",
        "An order can have multiple units.",
    ),
    (
        "Show channel, net revenue for June 2026.",
        "SELECT channel,SUM(revenue) FROM sales WHERE day LIKE '2026-06-%' GROUP BY channel;",
        "Net revenue excludes refunds and failed deliveries.",
    ),
    (
        "Return revenue, spend and CM2 totals in one row for Market B in Apr-Jun 2026.",
        "SELECT SUM(revenue),SUM(spend),SUM(cm2) FROM monthly WHERE channel='Market B' AND month BETWEEN '2026-04' AND '2026-06';",
        "Subtract all advertising costs, including spend that generated no orders.",
    ),
    (
        "Show channel, paid ROAS for all months combined. Round to 2 decimals.",
        "SELECT channel,ROUND(1.0*SUM(attributed)/NULLIF(SUM(spend),0),2) FROM monthly GROUP BY channel;",
        "Divide totals so high-spend months carry more weight.",
    ),
    (
        "Return payment, RTO percent from 0 to 100 for Web tier 3. Round to 2 decimals.",
        "SELECT payment,ROUND(100.0*AVG(rto),2) FROM sales WHERE channel='Web' AND tier=3 GROUP BY payment;",
        "The average of a 0/1 flag is a rate.",
    ),
    (
        "Join sales and products. Return category, total dispatched units for June 2026.",
        "SELECT category,SUM(qty) FROM sales JOIN products USING(sku) WHERE day LIKE '2026-06-%' GROUP BY category;",
        "An RTO still consumed outbound capacity.",
    ),
    (
        "Use ROW_NUMBER to count buyers with two or more kept orders. Return one number.",
        """WITH ranked AS (SELECT customer, ROW_NUMBER() OVER(PARTITION BY customer ORDER BY day,id) rn
FROM sales WHERE kept=1) SELECT COUNT(*) FROM ranked WHERE rn=2;""",
        "Each returning buyer has exactly one second purchase.",
    ),
    (
        "Use LAG to return month, change in Market B CM2 in rupees from the previous month for Apr-Jun 2026.",
        """WITH history AS (SELECT month,cm2-LAG(cm2) OVER(ORDER BY month) AS change
FROM monthly WHERE channel='Market B') SELECT * FROM history WHERE month>='2026-04';""",
        "Filter after ranking so April can see March.",
    ),
    (
        "Return cohort, six-month GP per buyer rounded to 2 decimals from cohorts. Mature groups only.",
        "SELECT cohort,ROUND(SUM(gp_per_buyer),2) FROM cohorts WHERE age<6 GROUP BY cohort HAVING COUNT(*)=6;",
        "Include acquisition month and the next five months.",
    ),
    (
        "Aggregate spend and revenue separately by day and channel. Return total spend, net revenue for Apr-Jun 2026 in one row.",
        """WITH a AS (SELECT day,channel,SUM(spend) cost FROM ads GROUP BY day,channel),
o AS (SELECT day,channel,SUM(revenue) net FROM sales GROUP BY day,channel)
SELECT SUM(cost),SUM(net) FROM a JOIN o USING(day,channel) WHERE day BETWEEN '2026-04-01' AND '2026-06-30';""",
        "Joining sales directly to both campaigns would double revenue.",
    ),
]


def run(db, sql):
    cursor = db.execute(sql)
    rows = cursor.fetchmany(51)
    print(" | ".join(d[0] for d in cursor.description))
    for row in rows[:50]:
        print(" | ".join(map(str, row)))
    if len(rows) > 50:
        print("Showing the first 50 rows.")
    return rows


def lab(shell):
    if not DB.exists():
        build(True)
    db = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    db.execute("PRAGMA query_only=ON")
    print("Finish SQL with ;    .tables   .schema sales   .quit")
    if not shell:
        print(".answer shows a solution. Result order is ignored.")
    i = score = 0
    while shell or i < len(TASKS):
        if not shell:
            prompt, answer, why = TASKS[i]
            print(f"\n{i + 1}/{len(TASKS)}  {prompt}")
        q = input("sql> ").strip()
        if q == ".quit":
            break
        if q == ".tables":
            print(
                " ".join(
                    r[0]
                    for r in db.execute(
                        "SELECT name FROM sqlite_master WHERE type IN ('table','view')"
                    )
                )
            )
            continue
        if q.startswith(".schema "):
            row = db.execute(
                "SELECT sql FROM sqlite_master WHERE name=?", (q[8:].strip(),)
            ).fetchone()
            print(row[0] if row else "Unknown name")
            continue
        if not shell and q == ".answer":
            print(answer)
            run(db, answer)
            print(why)
            i += 1
            continue
        if not q.lower().startswith(("select", "with")):
            print("Start with SELECT or WITH.")
            continue
        while not sqlite3.complete_statement(q):
            q += "\n" + input(" ... ")
        try:
            rows = run(db, q)
            if not shell:
                if Counter(rows) == Counter(db.execute(answer)):
                    print("Correct.", why)
                    score += 1
                    i += 1
                else:
                    print("Check your filters, units and column order.")
        except sqlite3.Error as err:
            print(err)
    if not shell:
        print(f"Solved {score} of {len(TASKS)}.")
    db.close()


if __name__ == "__main__":
    try:
        lab("--shell" in sys.argv)
    except (EOFError, KeyboardInterrupt):
        print("Session ended.")
