"""Native GTK4 Ouroboros session and power menu."""
from __future__ import annotations
import sys, subprocess, re, os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
try:
    from wallpaper import engine
except ImportError:
    engine=None
APP_ID="org.archhyprland.PowerMenu"
ACTIONS={
 "lock":("Lock","Lock the current session",("hyprlock",),False,"system-lock-screen"),
 "logout":("Log out","End the Hyprland session",("hyprctl","dispatch","exit"),True,"system-log-out"),
 "suspend":("Suspend","Suspend this computer",("systemctl","suspend"),True,"media-playback-pause"),
 "reboot":("Reboot","Restart this computer",("systemctl","reboot"),True,"system-reboot"),
 "shutdown":("Shut down","Power off this computer",("systemctl","poweroff"),True,"system-shutdown"),
}
DEFAULT={"accent":"#777777","accent_foreground":"#080808","surface_tint":"#202020","border":"#505050","focus":"#aaaaaa","foreground":"#f2f2f2"}
def palette_tokens():
    result=dict(DEFAULT)
    try: saved=engine.load_palette() if engine else {}
    except Exception: saved={}
    if isinstance(saved,dict):
        for key in result:
            value=saved.get(key)
            if isinstance(value,str) and re.fullmatch(r"#[0-9a-fA-F]{6}",value): result[key]=value
    return result
def build_css(palette):
    p=dict(DEFAULT)
    for key in p:
        value=palette.get(key)
        if isinstance(value,str) and re.fullmatch(r"#[0-9a-fA-F]{6}",value): p[key]=value
    return f"""
    window, .power-shell {{ background: alpha(#080a10,0.94); color: {p['foreground']}; }}
    .power-shell {{ padding: 28px; border: 1px solid {p['border']}; border-radius: 22px; }}
    .power-title {{ color: {p['foreground']}; font-size: 1.55em; font-weight: 750; }}
    .power-subtitle {{ color: alpha({p['foreground']},0.72); font-size: .95em; }}
    .power-action {{ min-width: 150px; min-height: 116px; padding: 16px; border-radius: 16px; border: 1px solid {p['border']}; background: {p['surface_tint']}; color: {p['foreground']}; }}
    .power-action:hover, .power-action:focus {{ background: {p['accent']}; color: {p['accent_foreground']}; border: 2px solid {p['focus']}; }}
    .power-action image {{ -gtk-icon-size: 32px; }}
    .power-action label {{ font-size: 1.05em; font-weight: 650; }}
    .cancel-action {{ background: transparent; border: 1px solid {p['border']}; }}
    """
def session_environment():
    """Preserve only the active graphical and user-bus session variables."""
    env = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home())}
    for key in ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE",
                "DBUS_SESSION_BUS_ADDRESS", "XDG_CURRENT_DESKTOP", "DISPLAY"):
        value = os.environ.get(key, "")
        if value and len(value) <= 1024 and "\\x00" not in value and "\\n" not in value:
            env[key] = value
    return env


def _gtk():
    try:
        import gi
        gi.require_version("Gtk","4.0")
        from gi.repository import Gtk, Gdk, Gio
        return Gtk,Gdk,Gio
    except (ImportError,ValueError) as exc:
        raise RuntimeError("GTK4 and python-gobject are required.") from exc
class PowerMenu:
    def __init__(self):
        self.Gtk,self.Gdk,self.Gio=_gtk()
        self.app=self.Gtk.Application(application_id=APP_ID,flags=self.Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.window=None
        self.app.connect("activate",self.activate)
    def activate(self,app):
        if self.window is not None and self.window.get_visible():
            self.window.present()
            return
        Gtk=self.Gtk
        provider=Gtk.CssProvider()
        provider.load_from_data(build_css(palette_tokens()).encode())
        display=self.Gdk.Display.get_default()
        Gtk.StyleContext.add_provider_for_display(display,provider,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        win=Gtk.ApplicationWindow(application=app)
        self.window=win
        win.set_title("Power Menu")
        win.set_default_size(720,390)
        win.set_resizable(False)
        win.add_css_class("power-shell")
        root=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
        title=Gtk.Label(label="Session controls",xalign=0);title.add_css_class("power-title")
        subtitle=Gtk.Label(label="Choose what you would like to do",xalign=0);subtitle.add_css_class("power-subtitle")
        root.append(title);root.append(subtitle)
        grid=Gtk.Grid(column_spacing=12,row_spacing=12)
        grid.set_column_homogeneous(True);grid.set_row_homogeneous(True)
        positions={"lock":(0,0),"logout":(1,0),"suspend":(2,0),"reboot":(0,1),"shutdown":(1,1)}
        for key,(label,description,command,confirm,icon) in ACTIONS.items():
            button=Gtk.Button()
            button.add_css_class("power-action")
            box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10)
            image=Gtk.Image.new_from_icon_name(icon)
            text=Gtk.Label(label=label)
            box.append(image);box.append(text);button.set_child(box)
            button.set_tooltip_text(description)
            button.connect("clicked",self.choose,key)
            grid.attach(button,*positions[key],1,1)
        root.append(grid)
        cancel=Gtk.Button(label="Cancel");cancel.add_css_class("cancel-action")
        cancel.set_halign(Gtk.Align.END);cancel.connect("clicked",lambda *_:win.close())
        root.append(cancel);win.set_child(root);win.present()
    def choose(self,_button,key):
        if ACTIONS[key][3]:
            Gtk=self.Gtk
            dialog=Gtk.MessageDialog(transient_for=self.window,modal=True,message_type=Gtk.MessageType.WARNING,buttons=Gtk.ButtonsType.NONE,text=f"{ACTIONS[key][0]}?",secondary_text=f"{ACTIONS[key][1]}. Are you sure?")
            dialog.add_button("Cancel",Gtk.ResponseType.CANCEL)
            dialog.add_button("Confirm",Gtk.ResponseType.ACCEPT)
            dialog.connect("response",self.confirmed,key);dialog.present()
        else:self.execute(key)
    def confirmed(self,dialog,response,key):
        dialog.close()
        if response==self.Gtk.ResponseType.ACCEPT:self.execute(key)
    def execute(self,key):
        try:
            subprocess.Popen(ACTIONS[key][2],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,close_fds=True,shell=False,env=session_environment())
        except OSError as exc:
            dialog=self.Gtk.MessageDialog(transient_for=self.window,modal=True,message_type=self.Gtk.MessageType.ERROR,buttons=self.Gtk.ButtonsType.CLOSE,text="Could not perform this action",secondary_text=str(exc)[:200])
            dialog.connect("response",lambda d,_:d.close());dialog.present();return
        self.window.close()
    def run(self):return self.app.run([])
def main():
    try:return PowerMenu().run()
    except RuntimeError as exc:
        print(exc,file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
