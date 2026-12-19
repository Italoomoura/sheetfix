"""Generate deliberately messy sales files in examples/messy/.

The problems are realistic ones: different separators and number formats, stray spaces,
"N/A" placeholders, empty lines, exact duplicates, near-duplicates ("A. Weber", "Tom Kline"),
an invalid e-mail, a date in the future, an unknown category and a negative quantity.
"""

from pathlib import Path

import pandas as pd

out = Path(__file__).parent / "messy"
out.mkdir(exist_ok=True)

jan = pd.DataFrame(
    {
        " Order Date ": [
            "03/01/2026",
            "04/01/2026",
            "04/01/2026",
            "05/01/2026",
            None,
            "07/01/2026",
            "03/01/2026",
            "03/01/2026",
        ],
        "Customer": [
            "  Anna Weber",
            "Max  Braun",
            "Max  Braun",
            "Lena Fischer",
            None,
            "Tom Klein",
            "  Anna Weber",
            "A. Weber",
        ],
        "Category": ["Books", "Games", "Games", "Books", None, "Music", "Books", "Books"],
        "Amount (EUR)": ["12,50", "€ 59,90", "€ 59,90", "1.234,00", None, "N/A", "12,50", "12,50"],
        "Qty": ["1", "2", "2", "10", None, "1", "1", "1"],
    }
)
jan.to_csv(out / "sales_january.csv", sep=";", index=False)

feb = pd.DataFrame(
    {
        "order date": [
            "2026-02-01",
            "2026-02-02",
            "2026-02-02",
            "2026-02-09",
            "2026-02-10",
            "2026-02-02",
        ],
        "customer": [
            "Lena Fischer",
            "Tom Klein",
            "Tom Klein",
            "Max Braun",
            "Nina Roth",
            "Tom Kline",
        ],
        "e-mail": [
            "lena@example.com",
            "tom@example.com",
            "tom@example.com",
            "max@example.com",
            "nina(at)example",
            "tom@example.com",
        ],
        "category": ["Music", "Games", "Games", "Books", "Games", "Games"],
        "amount_eur": ["19.99", "1,299.00", "1,299.00", "8.5", "45", "1,299.00"],
        "qty": [1, 1, 1, 3, 2, 1],
    }
)
mar = pd.DataFrame(
    {
        "Order Date": ["2026-03-02", "2026-03-05", "2027-03-07"],
        "Customer": ["Anna Weber", "Paul Schulz", "Lena Fischer"],
        "E-Mail": ["anna@example.com", "paul@example.com", "lena@example.com"],
        "Category": ["Toys", "Books", "Music"],
        "Amount EUR": ["$ 15.00", "22", "9,99"],
        "Qty": [1, -2, 1],
    }
)
with pd.ExcelWriter(out / "sales_q1.xlsx") as writer:
    feb.to_excel(writer, sheet_name="February", index=False)
    mar.to_excel(writer, sheet_name="March", index=False)

(out / "sales_february.xlsx").unlink(missing_ok=True)  # replaced by sales_q1.xlsx
print("Wrote sample files to", out)
