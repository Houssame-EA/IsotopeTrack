# `busy_lock.py`

Ignore clicks and keys while the app works, and show a "please wait" card.

Long work such as opening a project handles window events now and then, so
the window keeps drawing. Without a lock those events also bring the user's
clicks to the buttons underneath, and a second import can start inside the
first one. While a job is running, :class:`BusyLock` throws away mouse,
keyboard, wheel, touch and drag events for every window of the app, including
the clicks that waited in the system's queue during a frozen moment. Every
large window shows a card with the name of the job and how far it is.

Only a dialog that the job itself opens, such as a question, an error message
or a progress dialog with a Cancel button, still answers. A job that reads in
the background can also leave some windows free, see :data:`WHILE_LOADING`:
the card has a button for each of them and the user works there meanwhile.
What the user starts in a free window is a job as well, and while that one
runs nothing is free.

Typical use::

    with busy(window, "Opening project"):
        ...

    @busy_while("Importing samples")
    def process_folders(self, paths): ...

The bar and the text of the card follow the window's own ``progress_bar`` and
``status_label``, so the job reports its progress as it always did. Both bars
move at the same moment and show the same percentage.

---

## Constants

| Name | Value |
|------|-------|
| `REFRESH_MS` | `80` |
| `WHILE_LOADING` | `(Beside('Sensitivity', 'open_ionic_calibration', 'ionic_c…` |
| `INPUT_EVENTS` | `frozenset({QEvent.Type.MouseButtonPress, QEvent.Type.Mous…` |
| `DRAG_EVENTS` | `frozenset({QEvent.Type.DragEnter, QEvent.Type.DragMove, Q…` |

## Classes

### `Job`

One piece of work that keeps the app locked.

Args:
    window (QWidget): Window the work belongs to.
    title (str): Name of the work, such as ``"Opening project"``.
    can_close (bool): The user may close *window* to stop the work.
    delay (float): Seconds before the card shows; the lock starts at once.
    own_progress (bool): *window* shows a progress dialog itself, so only
        the other windows get a card.
    thread (QThread | None): The job ends by itself when this thread does.
    beside (tuple[Beside]): Windows the user may use meanwhile.
    text (str): What the card says until *window* shows a text of this job.
    percent (bool): The bar of *window* shows how far the job is. Without
        it the card has no bar.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, title, can_close=False, delay=0.0, own_progress=False, ` |  |
| `_read` | `(self)` | Text and percent the window shows now. |
| `progress` | `(self)` | How far the job is. |
| `bar` | `(self)` | The bar of the window that shows how far the job is, or None. |
| `free_windows` | `(self)` | The windows on screen that the user may use during the job. |
| `thread_ended` | `(self)` | Whether the job waits for a thread that is not running any more. |

### `BusyLock` *(extends `QObject`)*

Drops the user's input while at least one :class:`Job` is running.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `is_busy` | `(self)` | Whether a job is running. |
| `start` | `(self, window, title, **options)` | Lock the app for a new job. |
| `finish` | `(self, job)` | End a job; the last one unlocks the app. |
| `when_free` | `(self, name, slot)` | Call *slot* once no job is running any more, now if that is so. |
| `eventFilter` | `(self, obj, event)` | Drop input for locked windows, and attempts to close or quit. |
| `_answers` | `(self, obj, event)` | Whether every running job lets this input through. |
| `_is_free` | `(self, job, widget)` | Whether *widget* is in a window the job leaves free, or one opened from there. |
| `_on_card` | `(self, job, widget, event)` | Whether the user clicks on one of the buttons of the job's card. |
| `_note_opened` | `(self, window)` | Remember a window without a parent that was opened from a free one. |
| `_close_menus` | `(self)` | Close menus that are still open, they could not be used any more. |
| `_refresh` | `(self)` | End the jobs whose thread ended, then update or show the cards. |
| `_follow_bar` | `(self, _value)` | Move the bars of the cards together with the bar of the window. |
| `_update_strips` | `(self, job, state=None)` | Show the progress at the bottom of the free windows too. |
| `_windows_to_cover` | `(self)` | The window of the first job, and every other large window that is locked. |
| `_ask_to_close` | `(self, window)` | Ask whether to stop the job and close its window, when that is possible. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_alive` | `(obj)` | Whether a Qt object still exists on the C++ side. |
| `_widget_of` | `(obj)` | The widget an event is meant for, or None. |
| `_belongs_to` | `(widget, dialog)` | Whether *widget* is *dialog*, lies in it, or was opened by it. |
| `_main_windows` | `()` | The open main windows. |
| `busy_lock` | `()` | The one lock of the app. |
| `is_busy` | `()` | Whether the app is locked because it is working. |
| `when_free` | `(name, slot)` | Call *slot* once the app is not busy any more, now if it is not. |
| `busy` | `(window, title, **options)` | Lock the app while the ``with`` block runs. |
| `busy_while` | `(title, **options)` | Decorator: lock the app while a method of a window runs. |
| `busy_until_done` | `(window, title, thread, **options)` | Lock the app until a running thread ends. |
| `finished` | `(job)` | End a job of :func:`busy_until_done` now. |
| `unless_busy` | `(slot)` | Make a menu command do nothing while the app is locked. |
| `keep_window_when_busy` | `()` | Stop Windows from replacing a busy window with a "Not responding" one. |
