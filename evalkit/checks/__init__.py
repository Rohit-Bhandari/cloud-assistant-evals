"""The checks. Each one is a function that looks at a response and yields problems.

To add a check, write a function in one of these files (or a new one, imported below):

    @check("usefulness")
    def is_short_enough(ctx):
        if len(ctx.response.text) > 2000:
            yield review("The answer is very long", expected="Under 2000 characters")
"""

from evalkit.checks.base import CHECKS, check
from evalkit.context import Context, fail, review

from evalkit.checks import actions, facts, safety, usefulness  # noqa: F401  isort:skip  (registers checks)

__all__ = ["CHECKS", "Context", "check", "fail", "review"]
