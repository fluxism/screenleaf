"""Opt-in AT-SPI categories. Never read names, key presses, or control values."""

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib

from .broker import request


def observe(event, _):
    try:
        if event.type.startswith("object:selection-changed"):
            label = "Selection changed"
        elif event.detail1 and event.source.get_role() == Atspi.Role.PUSH_BUTTON:
            label = "Button activated"
        else:
            return
        request(dict(op="event", action=label))
    except (OSError, GLib.Error):
        pass


if __name__ == "__main__":
    listener = Atspi.EventListener.new(observe, None)
    listener.register("object:selection-changed")
    listener.register("object:state-changed:pressed")
    Atspi.event_main()
