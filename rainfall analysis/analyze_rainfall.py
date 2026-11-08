#!/usr/bin/env python3
"""Run the reproducible rainfall modelling, EDA, temporal, and reporting workflow."""
from pipeline import run

if __name__ == "__main__":
    result = run()
    print("Generated rainfall_analysis_report.md")
    print("Model metrics:")
    print(result["metrics"].to_string(index=False) if not result["metrics"].empty else "No evaluable metrics.")
