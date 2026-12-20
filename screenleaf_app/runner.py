"""KRunner hands the query off without exposing search results to Plasma."""

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

from .broker import request


class Runner(dbus.service.Object):
    @dbus.service.method("org.kde.krunner1", out_signature="a(sss)")
    def Actions(self):
        return []

    @dbus.service.method(
        "org.kde.krunner1", in_signature="s", out_signature="a(sssuda{sv})"
    )
    def Match(self, q):
        if not q.lower().startswith("screenleaf "):
            return []
        return [(q.partition(" ")[2], "Search in Screenleaf", "edit-find", 100, 1.0, {})]

    @dbus.service.method("org.kde.krunner1", in_signature="ss")
    def Run(self, q, _):
        request(dict(op="show", query=q))


if __name__ == "__main__":
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    runner = Runner(
        dbus.service.BusName("org.screenleaf.Runner", bus=dbus.SessionBus()), "/runner"
    )
    GLib.MainLoop().run()
