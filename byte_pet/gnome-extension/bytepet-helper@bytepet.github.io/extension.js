// Byte helper: espone su D-Bus lo stretto necessario perche' Byte
// sappia dove camminare e quando farsi da parte.
// Solo nomi delle app (WM_CLASS), rettangoli e stato di "Non disturbare":
// niente titoli, niente contenuti.

import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const BUS_NAME = 'io.github.bytepet.Helper';
const OBJECT_PATH = '/io/github/bytepet/Helper';
const IFACE = `
<node>
  <interface name="io.github.bytepet.Helper">
    <method name="GetState">
      <arg type="s" direction="out" name="json"/>
    </method>
  </interface>
</node>`;

function isMaximized(win) {
    if (typeof win.is_maximized === 'function')
        return win.is_maximized();
    return win.get_maximized() === Meta.MaximizeFlags.BOTH;
}

export default class BytePetHelper extends Extension {
    enable() {
        this._notifications = new Gio.Settings({schema_id: 'org.gnome.desktop.notifications'});
        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, this);
        this._dbus.export(Gio.DBus.session, OBJECT_PATH);
        this._nameId = Gio.bus_own_name_on_connection(
            Gio.DBus.session, BUS_NAME, Gio.BusNameOwnerFlags.NONE, null, null);
    }

    disable() {
        if (this._nameId) {
            Gio.bus_unown_name(this._nameId);
            this._nameId = 0;
        }
        this._dbus?.unexport();
        this._dbus = null;
        this._notifications = null;
    }

    GetState() {
        const display = global.display;
        const monitors = [];
        for (let i = 0; i < display.get_n_monitors(); i++) {
            const r = display.get_monitor_geometry(i);
            monitors.push({x: r.x, y: r.y, w: r.width, h: r.height});
        }
        const workspace = global.workspace_manager.get_active_workspace();
        const focus = display.get_focus_window();
        // get_window_actors() e' in ordine di sovrapposizione: dal basso verso l'alto
        const windows = global.get_window_actors()
            .map(actor => actor.get_meta_window())
            .filter(w => w && !w.minimized &&
                w.get_window_type() === Meta.WindowType.NORMAL &&
                (w.is_on_all_workspaces() || w.get_workspace() === workspace))
            .map(w => {
                const r = w.get_frame_rect();
                return {
                    x: r.x, y: r.y, w: r.width, h: r.height,
                    app: (w.get_wm_class() || '').toLowerCase(),
                    fullscreen: w.is_fullscreen(),
                    maximized: isMaximized(w),
                    focus: w === focus,
                    monitor: w.get_monitor(),
                };
            });
        const dnd = !this._notifications.get_boolean('show-banners');
        return JSON.stringify({monitors, windows, dnd});
    }
}
