// Byte helper per KWin (Plasma 5 e 6).
// Byte carica questo script da solo all'avvio e lo toglie quando si chiude.
// Manda a Byte solo nomi delle app (resourceClass) e rettangoli: niente titoli, niente contenuti.

var BYTE_SERVICE = "io.github.bytepet.Byte";
var BYTE_PATH = "/Byte";
var BYTE_IFACE = "io.github.bytepet.Byte";
var isKWin6 = typeof workspace.windowList === "function";
var lastSend = 0;

function allWindows() {
    if (workspace.stackingOrder) return workspace.stackingOrder;  // dal basso verso l'alto
    return isKWin6 ? workspace.windowList() : workspace.clientList();
}

function activeWindow() {
    return isKWin6 ? workspace.activeWindow : workspace.activeClient;
}

function rectOf(w) {
    var g = isKWin6 ? w.frameGeometry : w.geometry;
    return {x: g.x, y: g.y, w: g.width, h: g.height};
}

function onCurrentDesktop(w) {
    if (w.onAllDesktops) return true;
    if (isKWin6) return w.desktops.indexOf(workspace.currentDesktop) >= 0;
    return w.desktop === workspace.currentDesktop;
}

function monitors() {
    var out = [];
    if (isKWin6) {
        for (var i = 0; i < workspace.screens.length; i++) {
            var g = workspace.screens[i].geometry;
            out.push({x: g.x, y: g.y, w: g.width, h: g.height});
        }
    } else {
        for (var j = 0; j < workspace.numScreens; j++) {
            var a = workspace.clientArea(KWin.ScreenArea, j, 1);
            out.push({x: a.x, y: a.y, w: a.width, h: a.height});
        }
    }
    return out;
}

function monitorIndex(w) {
    return isKWin6 ? workspace.screens.indexOf(w.output) : w.screen;
}

function isMaximized(w) {
    var area = workspace.clientArea(KWin.MaximizeArea, w);
    var r = rectOf(w);
    return Math.abs(r.w - area.width) < 4 && Math.abs(r.h - area.height) < 4;
}

function send() {
    lastSend = Date.now();
    var act = activeWindow();
    var list = [];
    var ws = allWindows();
    for (var i = 0; i < ws.length; i++) {
        var w = ws[i];
        if (!w.normalWindow || w.minimized || !onCurrentDesktop(w)) continue;
        var r = rectOf(w);
        list.push({
            x: r.x, y: r.y, w: r.w, h: r.h,
            app: String(w.resourceClass || "").toLowerCase(),
            fullscreen: !!w.fullScreen,
            maximized: isMaximized(w),
            focus: w === act,
            monitor: monitorIndex(w)
        });
    }
    callDBus(BYTE_SERVICE, BYTE_PATH, BYTE_IFACE, "UpdateState", JSON.stringify({monitors: monitors(), windows: list}));
}

function sendSoon() {
    // mentre trascini una finestra arrivano tanti eventi: al massimo uno ogni 150 ms
    if (Date.now() - lastSend > 150) send();
}

function connectIf(sig, fn) {
    if (sig && sig.connect) sig.connect(fn);
}

function watch(w) {
    connectIf(w.frameGeometryChanged, sendSoon);
    connectIf(w.geometryChanged, sendSoon);
    connectIf(w.fullScreenChanged, send);
    connectIf(w.minimizedChanged, send);
    connectIf(w.interactiveMoveResizeFinished, send);
    connectIf(w.clientFinishUserMovedResized, send);
}

var existing = allWindows();
for (var i = 0; i < existing.length; i++) watch(existing[i]);

connectIf(workspace.windowAdded, function (w) { watch(w); send(); });
connectIf(workspace.clientAdded, function (w) { watch(w); send(); });
connectIf(workspace.windowRemoved, send);
connectIf(workspace.clientRemoved, send);
connectIf(workspace.windowActivated, send);
connectIf(workspace.clientActivated, send);
connectIf(workspace.currentDesktopChanged, send);
connectIf(workspace.screensChanged, send);
connectIf(workspace.numberScreensChanged, send);

send();
