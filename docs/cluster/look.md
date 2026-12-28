# `look.py`

The fonts and colours of the clustering figures, in the light and the dark theme.

---

## Constants

| Name | Value |
|------|-------|
| `ALGO_LINE_STYLES` | `{'K-Means': dict(color='#2563EB', ls='-', marker='o'), 'H…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `current_plot_palette` | `()` | Return the colours of the clustering figures and window in the theme of the app. |
| `mix` | `(first, second, part)` | Return a colour between two colours. |
| `font_scale` | `(cfg, role='label')` | Return a (FontProperties, color) pair scaled for a given text role. |
| `_text_color` | `(cfg)` | Resolve the colour for figure text in a theme-consistent way. |
| `muted_color` | `(cfg)` | Theme-aware muted colour for placeholder / empty-state text. |
| `empty_message` | `(ax, cfg, text)` | Draw a centered, theme- and font-consistent placeholder message. |
| `plot_theme` | `(cfg)` | Return plot colours (face, grid, text) for the active theme. |
| `bar_edge` | `(cfg)` | Return the colour that separates neighbouring bars: the plot background. |
| `style_ax` | `(ax, cfg, xlabel='', ylabel='', title='')` | Apply consistent visual styling to a matplotlib Axes. |
