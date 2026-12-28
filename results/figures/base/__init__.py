"""What all figures of the results canvas have in common.

``node``
    :class:`FigureNode`: the settings of a figure and the particles that reach it.
``window``
    :class:`FigureWindow`: the line of text, the buttons, the right-click menu
    and what happens after a change of the settings.
``matplotlib_window``, ``plot_window``
    The window of a figure that is drawn with Matplotlib or with pyqtgraph.
``settings``
    :class:`SettingsWindow`: the settings in boxes, with Apply, Done and Cancel.
``plot_canvas``, ``typed_texts``, ``cuts``
    Parts of the pyqtgraph figures: texts and colours that a double-click
    changes, and the y axis with a part left out.
"""
