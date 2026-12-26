"""Which warning a window shows: a button for each kind, and one card at the top right."""
from __future__ import annotations

import weakref

from PySide6.QtCore import QObject

from tools.theme import theme
from ui.warnings.card import WarningButton, WarningCard


def tick(messages):
    """A tick when nothing is left to do.

    Args:
        messages (list[ui.warnings.card.Message]): Those of a kind.

    Returns:
        str: To stand before the name of the kind; empty while something is
        left, or when nothing was done.
    """
    done = any(one.solved for one in messages) and all(one.solved or one.calm for one in messages)
    return "✓ " if done else ""


class Kind:
    """A kind of warning. Each window has its own, which say what is wrong now.

    Attributes:
        title (str): Such as ``"Signal drift"``.
    """

    title = ""

    def place(self):
        """What the messages are about, such as the open sample.

        Returns:
            object: The card starts again when it is another one.
        """

    def messages(self):
        """What is wrong now.

        Returns:
            list[ui.warnings.card.Message]: The most important one first.
        """
        raise NotImplementedError

    def button_text(self, messages):
        """What stands on the button.

        Args:
            messages (list[ui.warnings.card.Message]): From :meth:`messages`.
        """
        count = f"  {len(messages)}" if len(messages) > 1 else ""
        return f"{tick(messages)}{self.title}{count}"


class WarningBoard(QObject):
    """The warnings of one window.

    The button of a kind stays as long as there is something to say. The card
    comes by itself when something is left to do. Closing it only hides it, and
    it stays hidden until the user clicks a button.

    Attributes:
        card (WarningCard): The card.
        buttons (dict[Kind, WarningButton]): In the order of the kinds.
        shown (Kind | None): The one in the card.

    Args:
        window (QWidget): The window; held weakly.
        toasts (tools.toast.ToastManager): What keeps the card at the top
            right, above the small messages.
        add_button (callable): Puts a button into the window.
        kinds (list[Kind]): What it warns about, the most important one first.
        behind (QWidget | None): What fills the window, when that is not the
            central widget of a QMainWindow.
    """

    def __init__(self, window, toasts, add_button, kinds, behind=None):
        super().__init__(window)
        self._toasts = weakref.ref(toasts)
        self._closed = self._opened = False
        self._place, self._key = None, None
        self._messages = {}
        self.shown = None
        self.card = WarningCard(window, behind)
        self.buttons = {}
        for kind in kinds:
            button = self.buttons[kind] = WarningButton()
            button.clicked.connect(lambda _=False, kind=kind: self.toggle(kind))
            add_button(button)
        self.card.show_wanted.connect(self._show_in_window)
        self.card.action_wanted.connect(self._act)
        self.card.close_wanted.connect(self.close)
        self.card.step_wanted.connect(self.step)
        theme.themeChanged.connect(self._apply_theme)

    def _apply_theme(self, *_):
        for part in (self.card, *self.buttons.values()):
            part.apply_theme()

    def clear(self):
        """Start again, such as when the project is closed."""
        self._closed = self._opened = False
        self._place = self._key = self.shown = None
        self.refresh()

    def refresh(self):
        """Ask every kind what is wrong now, and show it."""
        place = tuple(kind.place() for kind in self.buttons)
        if place != self._place:
            self._place, self._key, self._opened = place, None, False
        self._messages = {kind: found for kind in self.buttons if (found := kind.messages())}
        self._choose()

    def _choose(self):
        """Decide which kind the card shows, and update the buttons."""
        to_do = [kind for kind, found in self._messages.items()
                 if any(not one.solved and not one.calm for one in found)]
        if self._closed:
            self.shown = None
        elif not (self._opened and self.shown in self._messages) and self.shown not in to_do:
            self.shown, self._key = (to_do[0] if to_do else None), None
        for kind, button in self.buttons.items():
            found = self._messages.get(kind)
            button.setVisible(bool(found))
            if found:
                button.say(kind.button_text(found), "\n".join(dict.fromkeys(
                    f"{one.isotope}  {one.value}" for one in found)), kind is self.shown)
        toasts = self._toasts()
        if self.shown is None:
            toasts.unpin(self.card)
            return
        self._fill()
        if self.card.isHidden():
            toasts.pin(self.card)
        else:
            toasts.arrange()

    def message(self):
        """The one in the card.

        Returns:
            ui.warnings.card.Message | None: None while the card is hidden.
        """
        found = self._messages.get(self.shown)
        if not found:
            return None
        return next((one for one in found if one.key == self._key), found[0])

    def _fill(self):
        found, message = self._messages[self.shown], self.message()
        self._key = message.key
        self.card.show_message(self.shown.title, message, found.index(message), len(found))

    def toggle(self, kind):
        """Open the card with a kind of warning, or hide it when it shows it already.

        Args:
            kind (Kind): The kind.
        """
        if kind is self.shown:
            self.close()
        else:
            self.open(kind)

    def open(self, kind):
        """Open the card.

        Args:
            kind (Kind): What it shows, when there is something to say.
        """
        if kind in self._messages:
            self._closed, self._opened = False, True
            self.shown, self._key = kind, None
            self._choose()

    def close(self):
        """Hide the card. Its buttons stay."""
        self._closed, self._opened = True, False
        self._choose()

    def step(self, by):
        """Go to another message of the same kind, around at the ends.

        Args:
            by (int): 1 for the next one, −1 for the one before.
        """
        found = self._messages[self.shown]
        self._key = found[(found.index(self.message()) + by) % len(found)].key
        self._opened = True
        self._choose()

    def _show_in_window(self):
        message = self.message()
        self.close()
        message.show()

    def _act(self, typed):
        message = self.message()
        if message is not None and message.act is not None:
            self._opened = True
            message.act(typed)
