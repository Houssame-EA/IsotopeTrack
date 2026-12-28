"""What the user does on the canvas, for the log of the app."""

import logging

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.actions")


def log_action(kind, text, details=None):
    """Write in the log what the user did.

    Args:
        kind (str): ``"CLICK"``, ``"DATA_OP"`` or ``"DIALOG_OPEN"``.
        text (str): What it was.
        details (dict | None): What belongs to it, such as the number of nodes.
    """
    try:
        from tools.logging_utils import logging_manager
        log = logging_manager.get_user_action_logger()
    except Exception:
        _itk_log.exception("There is no log for what the user does")
        return
    if log:
        log.log_action(kind, text, details or {})
