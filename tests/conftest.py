from pathlib import Path

import pandas as pd
import pytest


@pytest.fixture
def messy_dir(tmp_path: Path) -> Path:
    """A folder with a semicolon CSV (European numbers) and a two-sheet workbook."""
    folder = tmp_path / "messy"
    folder.mkdir()
    (folder / "jan.csv").write_text(
        "Order Date;Customer;Category;Amount (EUR)\n"
        "03/01/2026;  Anna Weber;Books;12,50\n"
        "03/01/2026;Anna Weber;Books;12,50\n"
        "03/01/2026;A. Weber;Books;12,50\n"
        ";;;\n"
        "04/01/2026;Max Braun;Games;N/A\n",
        encoding="utf-8",
    )
    with pd.ExcelWriter(folder / "q1.xlsx") as writer:
        pd.DataFrame(
            {
                "order date": ["2026-02-01", "2026-02-02"],
                "customer": ["Lena Fischer", "Tom Klein"],
                "e-mail": ["lena@example.com", "tom(at)example"],
                "category": ["Music", "Games"],
                "amount_eur": ["19.99", "1,299.00"],
            }
        ).to_excel(writer, sheet_name="Feb", index=False)
        pd.DataFrame(
            {
                "Order Date": ["2026-03-02"],
                "Customer": ["Paul Schulz"],
                "Category": ["Toys"],
                "Amount EUR": ["-5"],
            }
        ).to_excel(writer, sheet_name="Mar", index=False)
    return folder
