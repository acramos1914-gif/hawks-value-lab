"""Run everything end to end:  python -m src.pipeline [--refresh]

pull -> clean -> metric (+ benchmark) -> value -> Hawks fit -> spot-check -> docs/index.html
--refresh re-downloads every raw file; without it, cached raw files are reused.
"""
import sys

from . import clean, hawks_fit, metric, pull, report, spotcheck, value


def main(refresh: bool = False):
    steps = [("1/7 pull", lambda: pull.run(refresh=refresh)), ("2/7 clean", clean.run),
             ("3/7 metric + benchmark", metric.run), ("4/7 contract value", value.run),
             ("5/7 Hawks fit", hawks_fit.run), ("6/7 spot-check", spotcheck.run),
             ("7/7 report", report.build)]
    for name, fn in steps:
        print(f"[{name}]")
        fn()
    print("Done. Open docs/index.html")


if __name__ == "__main__":
    main(refresh="--refresh" in sys.argv)
