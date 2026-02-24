"""
exporter.py - Save results to CSV and Excel.
"""

import logging
from pathlib import Path
from typing import Dict, List

import pandas as pd

logger = logging.getLogger(__name__)

# Column order for the final spreadsheet
COLUMN_ORDER = [
    "School District",
    "School District Website",
    "Current Superintendent",
    "Hire Date",
    "Gender",
    "Email or Phone",
    "Prior Superintendent Experience",
    "Prior District Administration Experience",
    "Prior Principal Experience",
    "Internal vs External Hire",
    "Advanced Degree",
    "Public Profile",
    "Notes",
]


class DataExporter:
    def to_csv(self, records: List[Dict], path: Path) -> None:
        df = self._build_df(records)
        df.to_csv(path, index=False)
        logger.info(f"CSV saved → {path}")

    def to_excel(self, records: List[Dict], path: Path) -> None:
        df = self._build_df(records)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Superintendents")
            # Auto-size columns
            ws = writer.sheets["Superintendents"]
            for col_cells in ws.columns:
                max_len = max(
                    (len(str(cell.value or "")) for cell in col_cells), default=10
                )
                ws.column_dimensions[col_cells[0].column_letter].width = min(max_len + 4, 60)
        logger.info(f"Excel saved → {path}")

    @staticmethod
    def _build_df(records: List[Dict]) -> pd.DataFrame:
        df = pd.DataFrame(records)
        # Add missing columns
        for col in COLUMN_ORDER:
            if col not in df.columns:
                df[col] = ""
        # Reorder; keep any extra columns at the end
        extra = [c for c in df.columns if c not in COLUMN_ORDER]
        df = df[COLUMN_ORDER + extra]
        return df
