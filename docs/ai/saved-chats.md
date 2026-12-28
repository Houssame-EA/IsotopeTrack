# `saved_chats.py`

The conversations of the AI assistant as a project keeps them.

They are plain dictionaries, lists, texts, numbers and bytes, so that every
version of the app can open the project. A figure is kept twice: as a picture,
and packed as matplotlib knows it, so that it can be changed, enlarged and
saved as a drawing again. No part of this module needs a window.

---

## Constants

| Name | Value |
|------|-------|
| `VERSION` | `1` |
| `MOST_BYTES` | `4000000` |
| `OUTPUTS` | `('table', 'figure', 'text', 'finding')` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `pack_figure` | `(figure)` | A figure as bytes. |
| `unpack_figure` | `(packed)` | The figure of :func:`pack_figure`. |
| `plain` | `(value)` | A value with nothing in it but what every version of the app can read. |
| `record_table` | `(table)` | What is kept of a table: the cells as they are shown, without the values behind them. |
| `pack_chats` | `(conversations, current=0)` | The conversations for a project. |
| `unpack_chats` | `(saved)` | The conversations of :func:`pack_chats`. |
| `_is_message` | `(message)` | Whether something is a message as the models get it. |
| `result_of` | `(records)` | What a code gave, from its records. |
| `parts_of` | `(records)` | The records of a conversation in the parts that are shown together. |
| `ledger_of` | `(items)` | The findings of an exploration. |
| `items_of` | `(ledger)` | The findings of an exploration as plain values. |
