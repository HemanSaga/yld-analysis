#!/usr/bin/env python3
"""Run the complete rainfall-only training and reporting pipeline."""
from pipeline import run

if __name__ == "__main__":
    result = run()
    print(result["metrics"].to_string(index=False) if not result["metrics"].empty else "No evaluable metrics produced.")
