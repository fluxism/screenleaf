// Runs only for an explicitly started session. The receiver paces the next report.
function report() {
    const active = workspace.activeWindow;
    const windows = workspace.windowList().filter(w =>
        !w.minimized && !w.desktopWindow && !w.dock && !w.skipSwitcher &&
        (w.onAllDesktops || w.desktops.indexOf(workspace.currentDesktop) >= 0) &&
        (!w.activities.length || w.activities.indexOf(workspace.currentActivity) >= 0));
    const context = {
        desktop: workspace.currentDesktop.name,
        activity: workspace.currentActivity,
        unsafe: workspace.showingDesktop || workspace.windowList().some(w =>
            !w.minimized && (w.notification || w.criticalNotification || w.move || w.resize)),
        windows: windows.map(w => ({app:String(w.resourceClass || w.desktopFileName || ""),
            title:w.caption, full:w.fullScreen, active:w===active}))
    };
    callDBus("org.recall3.Context","/Context","org.recall3.Context","Report",
        JSON.stringify(context), function(again){ if (again) report(); });
}
report();
