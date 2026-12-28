# `reopen_chats.py`

The part of the chat window that keeps the conversations and shows those of a project again.

---

## Constants

| Name | Value |
|------|-------|
| `AT_ONCE` | `0.03` |

## Classes

### `SavedChats`

The methods of :class:`results.ai.dialog.AIChatDialog` for the conversations of a project.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_record` | `(self, kind, **data)` | Add an entry to what is kept of the conversation, for the project and the report. |
| `_record_result` | `(self, code, res, **more)` | Keep a code with what it gave. |
| `_record_exploration` | `(self, summary, findings)` | Keep what an exploration found. |
| `_remark` | `(self, text, kind='info')` | Show a remark in the conversation, and keep it. |
| `_tell_project` | `(self)` | Ask to save the project, as the conversations changed. |
| `saved_chats` | `(self)` | The conversations for the project, see :func:`results.ai.saved_chats.pack_chats`. |
| `_reopen_chats` | `(self, saved)` | Put the conversations of a project in the list, and show the one that was on screen. |
| `_show_waiting` | `(self, conversation, place=0)` | Show what a saved conversation has, a little at a time, so that the window does not stand still. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `result_widgets` | `(code, result, later=False)` | The tables, figures and texts that a code gave, and the code. |
| `widgets_of` | `(record, others)` | What was on screen for one part of a saved conversation. |
| `_exploration` | `(question, records)` | The panel of an exploration that is over. |
