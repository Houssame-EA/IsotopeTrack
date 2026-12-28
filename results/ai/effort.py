"""How much work the model puts into an answer, from Low to Extra."""
from __future__ import annotations

from dataclasses import dataclass

LOW, MEDIUM, HIGH, EXTRA = "Low", "Medium", "High", "Extra"


@dataclass(frozen=True)
class Effort:
    """What a level means.

    Attributes:
        name (str): As it is shown.
        about (str): What the user gets, in a few words.
        thinks (bool): The model reasons before it answers, when it can.
        thought_tokens (int): Room for that, beside the answer.
        least_context (int): Tokens that the context window needs for it.
        fixes (int): Times that failing code goes back to the model.
        figure_fixes (int): Times that a figure with problems goes back.
        checks (bool): The model checks its answer with other code before it ends.
    """

    name: str
    about: str
    thinks: bool = False
    thought_tokens: int = 0
    least_context: int = 0
    fixes: int = 3
    figure_fixes: int = 1
    checks: bool = False


EFFORTS = {level.name: level for level in (
    Effort(LOW, "Fastest, for simple questions", fixes=1, figure_fixes=0),
    Effort(MEDIUM, "For most questions"),
    Effort(HIGH, "Thinks before it answers, slower", thinks=True, thought_tokens=4096, least_context=16384),
    Effort(EXTRA, "Thinks longer, then checks its answer", thinks=True,
           thought_tokens=8192, least_context=32768, fixes=5, figure_fixes=2, checks=True))}


def effort_of(cfg):
    """The level that is chosen.

    Args:
        cfg (dict): Settings of the assistant.

    Returns:
        Effort: Medium when nothing, or something unknown, is chosen.
    """
    return EFFORTS.get(cfg.get("effort"), EFFORTS[MEDIUM])


def context_for(cfg):
    """The context window that a question gets.

    Args:
        cfg (dict): Settings: ``num_ctx`` is what the user chose, ``model_ctx``
            the most that the model can take, when it is known.

    Returns:
        int: Tokens, at least 2048.
    """
    try:
        chosen = int(cfg.get("num_ctx") or 8192)
    except (TypeError, ValueError):
        chosen = 8192
    wanted = max(2048, chosen, effort_of(cfg).least_context)
    most = int(cfg.get("model_ctx") or 0)
    return max(2048, min(wanted, most)) if most else wanted


def room_for_reply(cfg, reply):
    """Tokens that a reply may have, with the thinking before it.

    Args:
        cfg (dict): Settings of the assistant.
        reply (int): Tokens for the answer alone.

    Returns:
        int: At most half of the context window.
    """
    return max(reply, min(reply + effort_of(cfg).thought_tokens, context_for(cfg) // 2))


CHECK_PREFIX = "[CHECK]"


def check_request():
    """str: Asks the model to test its own answer, for the level Extra."""
    return (f"{CHECK_PREFIX} Now check your answer before the user relies on it. Pick what could most likely make it wrong: "
            "particles above the detector limit, values close to the detection limit, few particles, one run that "
            "dominates, two particles that arrived together, or a test that does not fit the data. "
            "Test that with ONE short ```python block, another way than before. Do not repeat the first analysis.")
