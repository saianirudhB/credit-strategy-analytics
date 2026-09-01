"""Run the whole analytics pipeline end to end.

This is a convenience wrapper around the individual steps so the project can be
reproduced with a single command::

    python -m src.run_pipeline

Steps, in order:
    1. generate_data     - synthetic customers / accounts / transactions
    2. validate_data     - data-quality checks + report
    3. clean_data        - fix the issues, write processed CSVs
    4. risk_analysis     - transparent rules-based risk score
    5. segmentation      - analytical customer segments + value proxy
    6. analysis          - portfolio metrics (also runs fraud/anomaly)
    7. scenario_analysis - lending-policy scenarios
    8. recommendations   - structured strategic recommendations
    9. build_database    - load processed data into SQLite for the SQL scripts
"""

from __future__ import annotations

import time

from src import (
    analysis,
    build_database,
    clean_data,
    generate_data,
    recommendations,
    risk_analysis,
    scenario_analysis,
    segmentation,
    validate_data,
)

STEPS = [
    ("generate_data", generate_data.main),
    ("validate_data", validate_data.main),
    ("clean_data", clean_data.main),
    ("risk_analysis", risk_analysis.main),
    ("segmentation", segmentation.main),
    ("analysis", analysis.main),
    ("scenario_analysis", scenario_analysis.main),
    ("recommendations", recommendations.main),
    ("build_database", build_database.main),
]


def main() -> None:
    start = time.time()
    for i, (name, fn) in enumerate(STEPS, 1):
        print("\n" + "=" * 70)
        print(f"STEP {i}/{len(STEPS)}: {name}")
        print("=" * 70)
        fn()
    print("\n" + "=" * 70)
    print(f"Pipeline complete in {time.time() - start:.1f}s")
    print("=" * 70)
    print("\nNext: streamlit run dashboard/app.py")


if __name__ == "__main__":
    main()
