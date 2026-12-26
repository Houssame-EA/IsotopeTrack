"""Settings that a new figure starts with, for the ``DEFAULT_CONFIG`` of the figures."""

FONT = {
    "font_family": "Times New Roman",
    "font_size": 10,
    "font_bold": False,
    "font_italic": False,
    "font_color": "#000000",
}
"""The font of the names, labels and numbers."""

PLOT = {
    "bg_color": "#FFFFFF",
    "show_box": True,
    "ticks_inside": False,
    "show_x_grid": False,
    "show_y_grid": False,
    "grid_alpha": 0.2,
}
"""The background, the frame and the grid of a pyqtgraph figure."""

EXPORT = {
    "bg_color": "#FFFFFF",
    "export_format": "svg",
    "export_dpi": 300,
    "use_custom_figsize": False,
    "figsize_w": 14.0,
    "figsize_h": 8.0,
}
"""The background, and the file that a Matplotlib figure is exported to."""

PIE = {
    "donut": False,
    "donut_hole_size": 0.4,
    "donut_center_text": "",
    "start_angle": 90,
    "shadow": False,
    "edge_color": "#FFFFFF",
    "edge_width": 1.5,
    "label_distance": 1.25,
    "label_bbox": True,
    "label_positions": {},
    "show_connection_lines": True,
    "connection_line_color": "#888888",
    "connection_line_style": "-",
    "legend_show": False,
    "legend_position": "best",
    "legend_outside": False,
}
"""How pies, their labels and their legend look."""
