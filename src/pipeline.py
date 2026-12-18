"""Run everything end to end:  python -m src.pipeline [--refresh]

pull -> clean -> metric (+ benchmark) -> value -> Hawks fit -> market watch
     -> spot-check -> docs/index.html + docs/market.html
--refresh re-downloads every raw file; without it, cached raw files are reused.
"""
import sys
import warnings

from . import clean, hawks_fit, market, metric, pull, report, report_market, spotcheck, value

warnings.filterwarnings("ignore", category=Warning, module="pandas")


def main(refresh: bool = False):
    steps = [("1/9 pull", lambda: pull.run(refresh=refresh)), ("2/9 clean", clean.run),
             ("3/9 metric + benchmark", metric.run), ("4/9 contract value", value.run),
             ("5/9 Hawks fit", hawks_fit.run), ("6/9 market watch", market.run),
             ("7/9 spot-check", spotcheck.run), ("8/9 main page", report.build),
             ("9/9 market page", report_market.build)]
    for name, fn in steps:
        print(f"[{name}]")
        fn()
    print("Done. Open docs/index.html and docs/market.html")


if __name__ == "__main__":
    main(refresh="--refresh" in sys.argv)
