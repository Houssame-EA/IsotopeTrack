"""The conversations of the AI assistant as a project keeps them.

They are plain dictionaries, lists, texts, numbers and bytes, so that every
version of the app can open the project. A figure is kept twice: as a picture,
and packed as matplotlib knows it, so that it can be changed, enlarged and
saved as a drawing again. No part of this module needs a window.
"""
from __future__ import annotations

import logging
import math
import pickle
import warnings
import zlib
from types import SimpleNamespace

from results.ai.exploration import FindingsLedger

_itk_log = logging.getLogger("IsotopeTrack.results.ai.saved_chats")

VERSION = 1
"""Of the form of :func:`pack_chats`."""

MOST_BYTES = 4_000_000
"""A packed figure that is larger, such as one with a million points, is kept as a picture only."""

OUTPUTS = ('table', 'figure', 'text', 'finding')
"""What stands behind the code that made it."""


def pack_figure(figure):
    """A figure as bytes.

    Args:
        figure (Figure): The figure.

    Returns:
        bytes | None: For :func:`unpack_figure`; None when it cannot be packed or is too large.
    """
    try:
        packed = zlib.compress(pickle.dumps(figure, protocol=4), 1)
    except Exception as problem:
        _itk_log.info("A figure is kept as a picture only: %s", problem)
        return None
    return packed if len(packed) <= MOST_BYTES else None


def unpack_figure(packed):
    """The figure of :func:`pack_figure`.

    Args:
        packed (bytes | None): The packed figure.

    Returns:
        Figure | None: None when it cannot be read, as with another version of matplotlib.
    """
    if not packed:
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            return pickle.loads(zlib.decompress(packed))
    except Exception as problem:
        _itk_log.info("A saved figure is shown as a picture: %s", problem)
        return None


def plain(value):
    """A value with nothing in it but what every version of the app can read.

    Args:
        value: Any value.

    Returns:
        dict | list | str | bytes | int | float | bool | None: Everything else becomes text.
    """
    if value is None or type(value) in (str, bytes, int, float, bool):
        return value
    if isinstance(value, dict):
        return {str(key): plain(part) for key, part in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [plain(part) for part in value]
    if hasattr(value, 'item') and getattr(value, 'ndim', 1) == 0:
        return plain(value.item())
    return str(value)


def record_table(table):
    """What is kept of a table: the cells as they are shown, without the values behind them."""
    return {key: value for key, value in table.items() if key != 'raw'}


REAL_DATA = 'live', 'code', 'number', 'data'
"""What of a check is for the Figure Builder, see :meth:`results.ai.widgets.FigureBubble.draw_live`."""


def record_check(check):
    """What is kept of the check of a figure, see :func:`results.ai.check.check_result`."""
    return {key: check.get(key) for key in ('state', 'words', 'png', 'packed', *REAL_DATA)} if check else None


def _check_of(record):
    """The check of a saved figure; None for a figure from before there were checks."""
    check = record.get('check')
    return {**check, 'figure': unpack_figure(check.get('packed'))} if isinstance(check, dict) else None


def pack_chats(conversations, current=0):
    """The conversations for a project.

    Args:
        conversations (Iterable): Each with ``title``, ``history`` and ``transcript``. Empty and private ones are left out.
        current (int): Which one is on screen.

    Returns:
        dict: For :func:`unpack_chats`; empty when there is nothing to keep.
    """
    kept, shown = [], 0
    for place, chat in enumerate(conversations):
        if not chat.transcript or getattr(chat, 'private', False):
            continue
        if place == current:
            shown = len(kept)
        kept.append({'title': str(chat.title), 'history': plain(chat.history), 'records': plain(chat.transcript)})
    return {'version': VERSION, 'current': shown, 'chats': kept} if kept else {}


def unpack_chats(saved):
    """The conversations of :func:`pack_chats`.

    Args:
        saved (dict | None): What the project has.

    Returns:
        tuple[list[dict], int]: Each with ``title``, ``history`` and ``records``, and which one was on screen.
        What cannot be read is left out.
    """
    if not isinstance(saved, dict) or not isinstance(saved.get('chats'), list):
        return [], 0
    chats = [{'title': str(chat.get('title') or 'Chat'),
              'history': [message for message in chat.get('history') or [] if _is_message(message)],
              'records': [record for record in chat['records'] if isinstance(record, dict)]}
             for chat in saved['chats'] if isinstance(chat, dict) and isinstance(chat.get('records'), list)]
    current = saved.get('current')
    return chats, current if isinstance(current, int) and 0 <= current < len(chats) else 0


def _is_message(message):
    """Whether something is a message as the models get it."""
    return (isinstance(message, dict) and message.get('role') in ('user', 'assistant')
            and isinstance(message.get('content'), str))


def result_of(records):
    """What a code gave, from its records.

    Args:
        records (list[dict]): Those behind the code, of the kinds :data:`OUTPUTS`.

    Returns:
        SimpleNamespace: With ``tables``, ``figures``, ``text``, ``findings`` and ``error``, like
        :class:`results.ai.sandbox.ExecResult`.
    """
    def of(kind):
        return [record for record in records if record.get('kind') == kind]
    return SimpleNamespace(
        tables=[record['table'] for record in of('table') if isinstance(record.get('table'), dict)],
        figures=[{'figure': unpack_figure(record.get('packed')), 'packed': record.get('packed'),
                  'png': record.get('png') or b'', 'title': record.get('title') or '', 'check': _check_of(record)}
                 for record in of('figure')],
        text='\n'.join(str(record.get('text') or '') for record in of('text')),
        findings=[{'claim': str(record.get('text') or '')} for record in of('finding')], error='')


def parts_of(records):
    """The records of a conversation in the parts that are shown together.

    Args:
        records (list[dict]): The records, oldest first.

    Returns:
        list[tuple[dict, list[dict]]]: A record and what belongs to it: to a code what it gave, and to the question
        of an exploration all that it did.
    """
    parts, exploring = [], False
    for record in records:
        kind = record.get('kind')
        if exploring and kind != 'user':
            parts[-1][1].append(record)
            exploring = kind != 'exploration'
        elif kind in OUTPUTS and parts and parts[-1][0].get('kind') == 'code':
            parts[-1][1].append(record)
        else:
            parts.append((record, []))
            exploring = bool(record.get('explore'))
    return parts


def ledger_of(items):
    """The findings of an exploration.

    Args:
        items (list[dict] | None): From :func:`items_of`.

    Returns:
        FindingsLedger: The findings, in the turns that found them.
    """
    ledger = FindingsLedger()
    for item in items or []:
        if isinstance(item, dict):
            ledger.add([item], item.get('turn') or 0)
    return ledger


def items_of(ledger):
    """The findings of an exploration as plain values."""
    return [{'claim': found.claim, 'evidence': found.evidence, 'turn': found.turn,
             **{name: value for name in ('n', 'p', 'effect')
                if (value := getattr(found, name)) is not None and math.isfinite(value)}}
            for found in ledger.findings]
