// KWin paces reports through asynchronous D-Bus replies. No keyboard events.
function report() {
  const active = workspace.activeWindow;
  const all = workspace.windowList();
  const visible = (w) =>
    !w.minimized &&
    (w.onAllDesktops || w.desktops.indexOf(workspace.currentDesktop) >= 0) &&
    (!w.activities.length ||
      w.activities.indexOf(workspace.currentActivity) >= 0);
  const windows = all.filter(
    (w) => !w.desktopWindow && !w.dock && (visible(w) || w.normalWindow),
  );
  const context = {
    desktop: workspace.currentDesktop.name,
    activity: workspace.currentActivity,
    unsafe:
      workspace.showingDesktop ||
      all.some(
        (w) =>
          visible(w) &&
          (w.notification || w.criticalNotification || w.move || w.resize),
      ),
    windows: windows.map((w) => ({
      app: String(w.resourceClass || w.desktopFileName || ""),
      title: w.caption,
      full: w.fullScreen,
      active: w === active,
      hidden: !visible(w),
      rect: [
        w.frameGeometry.x,
        w.frameGeometry.y,
        w.frameGeometry.width,
        w.frameGeometry.height,
      ],
    })),
  };
  callDBus(
    "org.screenleaf.Context",
    "/Context",
    "org.screenleaf.Context",
    "Report",
    JSON.stringify(context),
    function (again) {
      if (again) report();
    },
  );
}
report();
