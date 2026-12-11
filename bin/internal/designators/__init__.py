"""Mechanical designator bookkeeping for agent sessions: the ``desig`` command.

The rules implemented here live in claude/rules/turnstyle.md.  The gaps those rules
leave, the interpretation rules that fill them, the architecture, and
how to maintain this package are in docs/tool-spec-for-desig.md.  What this code does
is binding; a disagreement with those documents is raised for the owner to
settle (interpretation rule M12).
"""

from __future__ import annotations


class RefusedError(Exception):
    """The request breaks a rule or cannot be carried out; nothing was changed.

    ``desig`` exits with status 1.  The agent can usually correct the call itself.
    """


class DecisionNeededError(Exception):
    """A mechanical rule ran out and the user must decide; nothing was changed.

    ``desig`` exits with status 3.  The message is phrased so that the agent can put
    it to the user as a question rather than guess an answer.
    """
