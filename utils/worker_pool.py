"""Stop joblib's worker processes when the app closes."""

import sys


def stop_worker_pool():
    """Shut down joblib's pool of worker processes, if one was ever started.

    Asking loky for its pool creates one when there is none, together with a
    helper process. In the packaged app that helper is started with the app's
    own program, so closing the app opened a second copy of it for a few
    seconds. The pool is therefore only looked up where loky keeps it.

    Returns:
        bool: Whether there was a pool to stop.
    """
    loky = sys.modules.get("joblib.externals.loky.reusable_executor")
    pool = getattr(loky, "_executor", None)
    if pool is None:
        return False
    pool.shutdown(wait=True)
    return True
