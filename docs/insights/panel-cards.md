# `panel/cards.py`

The list of cards.

---

## Classes

### `CardsPart`

The list of findings: the cards under their headings, and the message when there are none.

| Method | Signature | Description |
|--------|-----------|-------------|
| `visible_suggestions` | `(self) → list[Suggestion]` | Return the cards for the picked plot types, ranked and de-duplicated. |
| `_render` | `(self, searching: bool=False, force: bool=False)` | Show the findings for the current filter, under their section headings. |
| `_apply_render` | `(self, busy: bool=False)` | Lay out the current findings, keeping cards that are already shown. |
| `_release_held` | `(self)` | Show findings that were held back while the pointer was over the list. |
| `_pointer_over_list` | `(self) → bool` | Whether the mouse is over the list of findings. |
| `eventFilter` | `(self, watched, event)` | Show held-back findings once the pointer leaves the list. |
| `_new_bar_clicked` | `(self)` | Show the findings that were held back, and log the click. |
| `_rebuild_cards` | `(self)` | Lay out section headings and cards, reusing the cards already on screen. |
| `_lay` | `(self, widget)` | Put a widget at the end of the list. |
| `_empty_list` | `(self, keep=())` | Take every widget out of the list, and delete those that are not kept. |
| `_fold` | `(self, title: str, hide: bool)` | Hide the cards under a heading, or show them again; new findings follow it. |
| `_card_source` | `(self, s: Suggestion) → str` | The card's line saying which samples, and which node, a finding comes from. |
| `_empty_message` | `(self) → str` | Explain why there are no cards, and what to do about it. |
| `_show_empty` | `(self)` | Show the empty-state message in place of the cards. |
| `_show_placeholder` | `(self, text: str)` | Put a short message where the cards would go. |
| `_clear_cards` | `(self)` | Remove every card and heading, leaving the trailing stretch in place. |
