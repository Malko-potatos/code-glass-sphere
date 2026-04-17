"""Council of perspectives — small set of specialist reviewers.

Not a swarm: 5~7 narrow experts each receive a different *sub-context* from
the graph + diff, then a Synthesizer reconciles their verdicts. Disagreement
between agents is surfaced as a risk signal in its own right.
"""

from risktool.council.base import Agent, Verdict
from risktool.council.synthesizer import Synthesizer

__all__ = ["Agent", "Synthesizer", "Verdict"]
