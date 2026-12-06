"""
Simple logging for citecheck, using Python's built-in logging.
One clear line per step, for example:
  12:00:01 INFO citecheck.finder | started
For more detail, set the environment variable CITECHECK_LOG_LEVEL to DEBUG.
"""
import logging
import sys

from core.config import settings

LINE_FORMAT = "%(asctime)s %(levelname)s %(name)s | %(message)s"
TIME_FORMAT = "%H:%M:%S"


def get_logger(step: str) -> logging.Logger:
    """Return the logger for one step, for example get_logger("finder")."""
    # All citecheck loggers share one parent. We set up only this parent, so
    # the log output of the old app does not change.
    parent = logging.getLogger("citecheck")
    if not parent.handlers:  # do the setup only once
        parent.setLevel(settings.CITECHECK_LOG_LEVEL.strip().upper())
        # On Windows, output sent to a file (for example "> run_log.txt") uses
        # cp1252, which cannot write characters such as "τ": the log line was
        # lost with a "Logging error". UTF-8 can write every character.
        # (The same line the check scripts use; some test streams lack reconfigure.)
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        handler = logging.StreamHandler(sys.stdout)  # print to the terminal
        handler.setFormatter(logging.Formatter(LINE_FORMAT, datefmt=TIME_FORMAT))
        parent.addHandler(handler)
        parent.propagate = False  # do not print the same line a second time
    return parent.getChild(step)
