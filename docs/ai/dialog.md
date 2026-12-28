# `dialog.py`

The AI Data Assistant chat window.

A question goes through three steps. The model writes code; the sandbox runs
it on the full particle table and the tables and figures appear in the
chat. If the code fails or a figure comes out empty, the model is shown the
problem and fixes it. Finally the model sees the exact results and writes
the takeaway, and any figure in that text that the code did not produce is
flagged.

Explore runs the same loop for several turns, keeping a plan and a ledger
of findings outside the chat history so nothing is lost when old messages
are trimmed, and writes its summary from that ledger.

---

## Constants

| Name | Value |
|------|-------|
| `MANY_PARTICLES` | `20000` |
| `NOT_SAVED` | `('custom_api_key',)` |
| `DEFAULT_QUESTION` | `'Explore the dataset for anything surprising: molar ratio…` |
| `CHIPS` | `4` |

## Classes

### `AIChatDialog` *(extends `ModelSide, SavedChats, SendsFigures, QDialog`)*

Chat window of the AI Assistant node.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, ai_node, pw=None)` | Build the window. |
| `_cur` | `(self)` | The conversation on screen. |
| `_history` | `(self)` | Chat history of the conversation on screen. |
| `_widgets` | `(self)` | Widgets of the conversation on screen. |
| `_cl` | `(self)` | Layout holding the conversation's bubbles. |
| `_cw` | `(self)` | Widget holding the conversation's bubbles. |
| `_scroll` | `(self)` | Scroll area of the conversation on screen. |
| `_num_ctx` | `(self)` | Context window of the configured model, large enough for the chosen effort. |
| `_reply_room` | `(self)` | Tokens kept free for a reply and the thinking before it. |
| `_working` | `(self)` | Whether a question, an exploration or the start of a model is going on. |
| `_worker_cfg` | `(self)` | Backend settings for one request, with the reply budget set. |
| `_fit` | `(self, messages, system, pinned=0)` | The messages that fit beside the system prompt and the reply. |
| `_system_prompt` | `(self, mode='chat')` | System prompt for the current data, cached until the data changes. |
| `_add_widget` | `(self, w)` | Append a widget to the conversation on screen. |
| `_busy` | `(self, label)` | Show that the model works. Another question can be written and waits in the line. |
| `_idle` | `(self)` | Release the worker after the model finished, take over what waited, and go on with the line. |
| `_next_question` | `(self)` | Ask the first question of the line, when nothing else is going on. |
| `_begin` | `(self, waiting)` | Start with a question: with the model running and the particles read. |
| `_await_particles` | `(self, state)` | Go on with a question once the particle table is there. |
| `_put_back` | `(self, waiting)` | Put a question that could not be asked back: in the box, or at the start of the line. |
| `_edit_waiting` | `(self, waiting)` | Put a question of the line into the box, to change it. |
| `_start_worker` | `(self, messages, system, on_done, on_error=None, stream_to_bubble=True` | Start one streaming request. |
| `_send` | `(self)` | Send the composer text as a question about the data, or put it in the line while the model works. |
| `_submit` | `(self, waiting)` | Ask a question now, or after those before it. A line that is held stays held. |
| `_start_question` | `(self, text, attachments)` | Ask the model a question. |
| `_request_answer` | `(self)` | Ask the model for an answer to the latest message. |
| `_run_codes` | `(self, codes, on_done)` | Run code blocks one after the other in the background. |
| `_next_code` | `(self)` | Start the next queued code block, or hand all results on. |
| `_hold_focus` | `(self)` | Keep the chat window in front while results are being added. |
| `_on_code_result` | `(self, code, res)` | Keep one code block's result and move on to the next. |
| `_show_result` | `(self, code, res)` | Put a result's tables, figures and text in the chat. |
| `_on_done` | `(self, full)` | Handle the model's answer: run its code, fix problems, then explain. |
| `_after_codes` | `(self, results)` | Show the results, ask for fixes when needed, then ask for the takeaway. |
| `_on_interpret_done` | `(self, full)` | Show the grounded takeaway and check its numbers. |
| `_check_answer` | `(self)` | Let the model test its own answer once with other code, for the effort Extra. |
| `_finish_turn` | `(self)` | End a question: scroll, unlock the input. |
| `_on_err` | `(self, err)` | Show a backend error and unlock the input. The question goes back to the box. |
| `_show_error` | `(self, text)` | Show what went wrong in the conversation, and in its report. |
| `_drop_widget` | `(self, widget)` | Take a widget out of the conversation. |
| `_do_stop` | `(self)` | Stop what is going on, wherever it is. The questions in the line are kept, but not asked. |
| `_clear_chat` | `(self)` | Empty the conversation on screen. |
| `_explore` | `(self)` | Start a multi-turn exploration of the data. |
| `_start_exploration` | `(self, question)` | Begin an exploration. |
| `_await_first_look` | `(self, thread, holder, state)` | Start the first turn once the first look is ready. |
| `_run_exploration_turn` | `(self)` | Ask the model for its next query. |
| `_on_exp_turn_done` | `(self, full)` | Run the turn's code, record findings and continue or finish. |
| `_on_exp_code_done` | `(self, results, rationale, done)` | Record a turn's result and continue or finish the exploration. |
| `_on_exp_err` | `(self, err)` | Handle a backend error during exploration. |
| `_finalize_exploration` | `(self, reason='')` | Ask for the final summary, written from the recorded findings. |
| `_on_exp_summary_done` | `(self, full)` | Show the summary, check its numbers and keep it in the chat history. |
| `_on_exp_summary_err` | `(self, err)` | Handle a failed summary request. |
| `_keep_unfinished_exploration` | `(self, reason)` | Keep what an exploration found when it ends before its summary. |
| `_teardown_exploration` | `(self)` | Forget the exploration state. |
| `update_data_context` | `(self, data)` | Receive new particle data from the node. |
| `_read_particles` | `(ds)` | Make the particle table. Runs in a thread. |
| `_particles_read` | `(self, thread)` | Offer questions about the data once the particle table is there. |
| `_update_sug` | `(self, data)` | Rebuild the suggestion chips for the current data and enable Explore. |
| `_about_data` | `(self)` | str: What is connected, in a line. |
| `_show_start` | `(self)` | Show the start page while the conversation has no messages, else the messages and the chips. |
| `_ask` | `(self, question)` | Send a question that was clicked. What is written in the box stays there. |
| `_export_report` | `(self)` | Save the conversation on screen as an HTML report. |
| `_tool` | `(self, text, icon, tip, slot)` | A toolbar button in the Figure Builder style. |
| `_sep` | `(self)` | A thin vertical separator for the toolbar. |
| `_build_ui` | `(self)` | Build the toolbar, conversation list, chat panel and composer. |
| `_toggle_sidebar` | `(self)` | Show or hide the conversation list, and remember the choice. |
| `_save_sidebar_state` | `(self)` | Remember whether the conversation list is shown and how wide it is. |
| `_restore_sidebar_state` | `(self)` | Apply the conversation list width and visibility chosen last time. |
| `_on_glass_active` | `(self, inset)` | Frosted backdrop is on: the conversation list runs up under the window buttons. |
| `_update_toolbar_inset` | `(self)` | Keep the toolbar clear of the window buttons when the list is hidden. |
| `_fit_toolbar` | `(self)` | Hide toolbar tools from the right when they do not fit, behind a » menu. |
| `_fill_overflow_menu` | `(self)` | List the tools that did not fit in the toolbar. |
| `_tell` | `(self, text)` | Write a remark into the conversation; an empty one keeps its start page. |
| `_open_customize` | `(self)` | Open the appearance settings. |
| `_update_counter` | `(self, n_chars)` | Show the composer's character count and token estimate. |
| `eventFilter` | `(self, obj, event)` | Outline the message box while typing; re-fit the toolbar when it resizes. |
| `_add_conv_list_item` | `(self, conv, is_current=False)` | Create the sidebar entry for an existing Conversation. |
| `_new_conversation` | `(self, switch_to=True)` | Create a new conversation, add it to the stack and sidebar. |
| `_switch_conversation` | `(self, conv_id)` | Switch to the conversation with the given id. Saves the current draft |
| `_delete_conversation` | `(self, conv_id)` | Delete a conversation. If it's the current one, switch to a neighbour. |
| `_maybe_set_conv_title` | `(self, text)` | If the current conversation still has its auto-generated title and |
| `_set_sidebar_enabled` | `(self, enabled)` | Enable/disable conversation switching (used during streaming). |
| `_attach_file` | `(self)` | Let the user attach an image, PDF or text file to the next message. |
| `_add_preview` | `(self, name, kind, entry, image_b64=None)` | Show an inline preview chip inside the composer |
| `_remove_preview` | `(self, prev)` | Remove one preview chip and its pending file. |
| `_clear_attachments` | `(self)` | Remove every pending attachment from the composer. |
| `_on_composer_resize` | `(self, dy)` | User dragged the resize handle. dy > 0 = drag down (shrink), |
| `_reset_composer_height` | `(self)` | Double-click on the handle → back to auto-grow. |
| `_on_tok` | `(self, t)` | Append a streamed token to the live reply. |
| `_on_usage` | `(self, prompt_tokens, completion_tokens)` | Show the token counts reported by the backend for the last reply. |
| `_on_thought` | `(self, characters)` | Show that the model is thinking, and how much it thought. |
| `_on_stats` | `(self, n, el)` | Show the generation speed. |
| `_enable` | `(self)` | Re-enable the composer and the sidebar. |
| `_style_sug_btn` | `(self, btn)` | Mark a suggestion chip for the window stylesheet. |
| `_update_sug_style` | `(self)` | Kept for callers; chips are styled by the window stylesheet. |
| `_on_global_theme_change` | `(self, name)` | Follow the application theme. |
| `_window_qss` | `(self)` | The Figure Builder stylesheet plus the chat window's own pieces. |
| `_set_dot` | `(self, kind)` | Colour the connection dot. |
| `_apply_theme` | `(self)` | Restyle the whole window for the current theme and font size. |
| `_add_user` | `(self, t)` | Show a user message. |
| `_add_ai` | `(self, t)` | Show an assistant message. |
| `_scrollb` | `(self, force=False)` | Scroll the chat to the newest message, unless the user scrolled up to read. |
| `shutdown` | `(self, release=False)` | Stop background work, and optionally free the model's memory. |
| `closeEvent` | `(self, event)` | Stop any running request when the window closes, and free the model's memory if set to. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_icon` | `(name, color)` | A qtawesome icon, or an empty icon when qtawesome is unavailable. |
