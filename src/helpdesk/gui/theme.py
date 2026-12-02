"""Small visual toolkit for the Tkinter GUI.

Tkinter does not ship rounded containers or buttons, so the two widgets below
draw their own background on a Canvas. They keep the presentation layer
self-contained and avoid adding a UI dependency just for rounded corners.
"""

import tkinter as tk

BG = "#eef3fb"
CARD = "#ffffff"
BORDER = "#dce5f2"
TEXT = "#0f172a"
MUTED = "#64748b"
ACCENT = "#2563eb"
ACCENT_DARK = "#1d4ed8"
HEADER = "#0f172a"
HEADER_MUTED = "#94a3b8"
SUCCESS = "#059669"
WARNING = "#d97706"
DANGER = "#dc2626"

STATUS_COLORS = {
    "OPEN": ("#dbeafe", "#1d4ed8"),
    "IN_PROGRESS": ("#fef3c7", "#92400e"),
    "RESOLVED": ("#d1fae5", "#047857"),
    "CLOSED": ("#e5e7eb", "#374151"),
}

PRIORITY_TAGS = {
    "CRITICAL": ("#fee2e2", "#991b1b"),
    "HIGH": ("#ffedd5", "#9a3412"),
}


def rounded_rect(canvas, x1, y1, x2, y2, radius, **kwargs):
    """Draw a smooth rounded rectangle and return its canvas item id."""
    radius = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + radius, y1,
        x2 - radius, y1,
        x2, y1,
        x2, y1 + radius,
        x2, y2 - radius,
        x2, y2,
        x2 - radius, y2,
        x1 + radius, y2,
        x1, y2,
        x1, y2 - radius,
        x1, y1 + radius,
        x1, y1,
    ]
    return canvas.create_polygon(
        points, smooth=True, splinesteps=36, **kwargs
    )


class RoundedCard(tk.Canvas):
    """A Canvas that draws a rounded card and hosts a normal frame inside."""

    def __init__(
        self,
        parent,
        *,
        bg: str = CARD,
        border: str = BORDER,
        radius: int = 16,
        padding: int = 14,
        **kwargs,
    ) -> None:
        parent_bg = parent.cget("bg") if isinstance(parent, tk.Widget) else BG
        super().__init__(
            parent,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            **kwargs,
        )
        self._bg = bg
        self._border = border
        self._radius = radius
        self._padding = padding
        self.inner = tk.Frame(self, bg=bg)
        self._window = self.create_window(
            padding, padding, anchor="nw", window=self.inner
        )
        self.bind("<Configure>", self._redraw)

    def _redraw(self, event) -> None:
        if event.width < 4 or event.height < 4:
            return
        self.delete("card")
        rounded_rect(
            self,
            1,
            1,
            event.width - 1,
            event.height - 1,
            self._radius,
            fill=self._bg,
            outline=self._border,
            width=1,
            tags="card",
        )
        self.tag_lower("card")
        self.itemconfigure(
            self._window,
            width=max(1, event.width - 2 * self._padding),
            height=max(1, event.height - 2 * self._padding),
        )


class RoundedButton(tk.Canvas):
    """A flat, rounded button with a hover state."""

    def __init__(
        self,
        parent,
        text: str,
        command,
        *,
        bg: str = ACCENT,
        fg: str = "white",
        hover: str | None = None,
        width: int = 120,
        height: int = 36,
        radius: int = 10,
        font=("Segoe UI", 9, "bold"),
    ) -> None:
        parent_bg = parent.cget("bg") if isinstance(parent, tk.Widget) else BG
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._command = command
        self._bg = bg
        self._hover = hover or _shade(bg)
        self._shape = rounded_rect(
            self,
            1,
            1,
            width - 1,
            height - 1,
            radius,
            fill=bg,
            outline="",
            tags="shape",
        )
        self._text = self.create_text(
            width / 2,
            height / 2,
            text=text,
            fill=fg,
            font=font,
        )
        self.bind("<Button-1>", self._click)
        self.bind("<Enter>", lambda _event: self.itemconfigure(
            self._shape, fill=self._hover
        ))
        self.bind("<Leave>", lambda _event: self.itemconfigure(
            self._shape, fill=self._bg
        ))

    def _click(self, _event) -> None:
        self._command()

    def set_text(self, text: str) -> None:
        self.itemconfigure(self._text, text=text)


def _shade(color: str, factor: float = 0.88) -> str:
    """Darken a #rrggbb colour slightly for the hover state."""
    color = color.lstrip("#")
    if len(color) != 6:
        return f"#{color}"
    red, green, blue = (int(color[index:index + 2], 16) for index in (0, 2, 4))
    return "#{:02x}{:02x}{:02x}".format(
        int(red * factor), int(green * factor), int(blue * factor)
    )
