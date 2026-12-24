"""Compact field guide and group-by-first generation for expensive SQL."""

from checked import run
from first import SYSTEM

POLICY = (
    SYSTEM
    + """
Execution plan: SQLite scans large review and attribute tables. Preaggregate each child table ONCE by foreign key. Prefer grouped joins, IN or NOT IN (filter NULL keys) over correlated subqueries and repeated EXISTS. Use one aggregate over conditional cases if possible. Avoid repeated joins to raw detail. For a proportion of products, form one row per eligible product first. Establish which rows enter the denominator from the exact wording; when the statement restricts to products with recorded measurements, exclude missing ones before grouping. A missing measurement may itself be the target. Distinguish the population for computing a reference value from any subsequent selection. Use current numeric data before rounded display conversions. Only reuse a previous example if its unit and population agree. Never output a placeholder query. Use scalar for the final result. Return a compact SELECT with no SQL comments."""
)


def decide(agent):
    return run(agent, system=POLICY)
