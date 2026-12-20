"""Compare F, L, adaptive verification and adaptive verification with only the strong model.

By default run the 50 engineering fixtures offline. Real calls require --live, --config,
--budget-usd, explicit --cases and an interactive terminal for per-action approvals.
"""

from dataclasses import replace
from functools import partial

import run_engineering_study as engineering
import run_recovery_study as runner
from recovery_live import HistoricalLive
from report_recovery_study import ADAPTIVE_SUITE

CATALOG = replace(engineering.CATALOG, suite=ADAPTIVE_SUITE)
trial = partial(engineering.trial, catalog=CATALOG)


def main(argv=None):
    return runner.main(
        argv,
        catalog=CATALOG,
        trial_fn=trial,
        live_cls=HistoricalLive,
        description=__doc__,
    )


if __name__ == "__main__":
    raise SystemExit(main())
