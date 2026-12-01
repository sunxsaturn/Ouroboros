#!/usr/bin/env python3
"""GTK4 local Wallpaper folder and rotation application."""
from __future__ import annotations
import sys
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
from wallpaper import engine, session  # noqa: E402

def _gtk():
    try:
        import gi
        gi.require_version("Gtk","4.0")
        from gi.repository import Gio,Gtk
    except (ImportError,ValueError) as exc: raise RuntimeError("GTK4 and python-gobject are required for Wallpaper.") from exc
    return Gio,Gtk

class WallpaperApplication:
    def __init__(self):
        self.Gio,self.Gtk=_gtk()
        self.app=self.Gtk.Application(application_id="org.archhyprland.Wallpaper",flags=self.Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.prefs=engine.load_preferences(); self.window=None; self.chooser=None
        self.folder_label=self.count_label=self.picture=self.palette_label=self.schedule_label=self.status=None
        self.interval=self.custom=self.order=self.toggle=None
        self.live_check_label=None
        self.app.connect("activate",self.activate)
    def label(self,text,title=False):
        x=self.Gtk.Label(label=text,xalign=0,wrap=True)
        if title: x.add_css_class("title-2")
        return x
    def button(self,text,callback):
        x=self.Gtk.Button(label=text); x.connect("clicked",callback); x.set_halign(self.Gtk.Align.START); return x
    def status_text(self,text):
        if self.status: self.status.set_text(text)
    def activate(self,_app):
        Gtk=self.Gtk; self.window=Gtk.ApplicationWindow(application=self.app)
        self.window.set_title("Arch Hyprland Wallpaper"); self.window.set_default_size(820,660); self.window.set_size_request(640,520)
        root=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=14)
        root.set_margin_top(24); root.set_margin_bottom(22); root.set_margin_start(28); root.set_margin_end(28)
        root.append(self.label("WALLPAPER",True))
        root.append(self.label("Choose a local folder. Only images directly inside that folder are rotated; nothing is downloaded, moved or modified."))
        source=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
        source.append(self.label("Image folder",True)); self.folder_label=self.label("")
        source.append(self.folder_label); source.append(self.button("Choose folder…",self.choose_folder))
        source.append(self.button("Rescan folder",self.rescan)); self.count_label=self.label("")
        source.append(self.count_label)
        folder_actions=Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,spacing=8)
        folder_actions.append(self.button("Clear folder",self.clear_folder))
        source.append(folder_actions)
        root.append(source)
        root.append(self.label("Current wallpaper",True))
        self.picture=Gtk.Picture(); self.picture.set_can_shrink(True); self.picture.set_size_request(-1,250); root.append(self.picture)
        self.palette_label=self.label("Wallpaper palette: not generated yet."); root.append(self.palette_label)
        self.schedule_label=self.label("Next change: not scheduled"); root.append(self.schedule_label)
        grid=Gtk.Grid(column_spacing=14,row_spacing=9); grid.set_hexpand(True)
        self.interval=Gtk.DropDown.new_from_strings(["5 minutes","10 minutes","15 minutes","30 minutes","1 hour","Custom"])
        self.custom=Gtk.SpinButton.new_with_range(5,1440,5)
        self.interval.connect("notify::selected", self.interval_changed)
        self.order=Gtk.DropDown.new_from_strings(["Sequential","Random"])
        for row,(title,control) in enumerate((("Rotation interval",self.interval),("Custom interval (minutes)",self.custom),("Order",self.order))):
            grid.attach(self.label(title),0,row,1,1); grid.attach(control,1,row,1,1)
        root.append(grid)
        actions=Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,spacing=8)
        actions.append(self.button("Save settings",self.save_options))
        actions.append(self.button("Previous",self.previous)); actions.append(self.button("Next",self.next))
        self.toggle=self.button("Start rotation",self.toggle_rotation); actions.append(self.toggle); root.append(actions)

        acceptance = Gtk.Expander(label="Live-session acceptance")
        acceptance_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        acceptance_box.append(self.label(
            "Run read-only checks from this graphical session. They do not change wallpapers, reload services, capture the screen or modify settings."
        ))
        acceptance_box.append(self.button("Run live checks", self.run_live_checks))
        self.live_check_label = self.label("Not checked in this desktop session.")
        acceptance_box.append(self.live_check_label)
        acceptance_box.append(self.label(
            "After readiness passes, use Next once to check the visual accent change. For timed acceptance, select 5 minutes, start rotation and observe one scheduled change."
        ))
        acceptance.set_child(acceptance_box)
        root.append(acceptance)

        self.status=self.label(""); root.append(self.status); self.window.set_child(root)
        self.load_controls(); self.refresh(); self.window.present()
    def interval_changed(self,*_args):
        if self.custom is not None and self.interval is not None:
            self.custom.set_sensitive(self.interval.get_selected()==5)
    def load_controls(self):
        seconds=int(self.prefs["interval_seconds"]); standard={300:0,600:1,900:2,1800:3,3600:4}
        self.interval.set_selected(standard.get(seconds,5)); self.custom.set_value(max(5,seconds//60))
        self.custom.set_sensitive(self.interval.get_selected()==5)
        self.order.set_selected(0 if self.prefs["order"]=="sequential" else 1)
        self.toggle.set_label("Pause rotation" if self.prefs["active"] else "Start rotation")
        self.update_schedule_label()
    def update_schedule_label(self):
        due=int(self.prefs.get("next_change",0))
        if self.prefs.get("active") and due:
            when=datetime.fromtimestamp(due).astimezone()
            self.schedule_label.set_text("Next change: " + when.strftime("%a %d %b, %H:%M"))
        elif self.prefs.get("last_error"):
            self.schedule_label.set_text("Rotation paused: " + str(self.prefs["last_error"]))
        elif self.prefs.get("folder"):
            self.schedule_label.set_text("Next change: paused")
        else:
            self.schedule_label.set_text("Next change: not scheduled")
    def refresh(self):
        folder=str(self.prefs["folder"]); self.folder_label.set_text(folder or "No folder selected")
        if not folder:
            self.images=[]
            self.count_label.set_text("Choose a folder to scan local images.")
            self.picture.set_file(None)
            self.update_schedule_label()
            return
        try:
            self.images=engine.scan_folder(folder); self.count_label.set_text(f"{len(self.images)} supported image file(s) in this folder.")
            current=str(self.prefs["current"])
            if current and Path(current).is_file(): self.picture.set_filename(current)
            else: self.picture.set_file(None)
            palette=engine.load_palette()
            self.palette_label.set_text(
                f"Accent {palette['accent']} · Secondary {palette['secondary']} · {palette['mode'].title()}"
                if palette else "Wallpaper palette: not generated yet.")
            self.update_schedule_label()
        except (engine.WallpaperError,OSError) as exc:
            self.images=[]; self.count_label.set_text(str(exc)); self.status_text(str(exc))
            self.update_schedule_label()
    def run_live_checks(self,*_args):
        try:
            live = session.collect_session()
            wallpaper = session.collect_wallpaper_state()
            lines = [
                f"Session: {live['status']}",
                f"Wallpaper state: {wallpaper['status']}",
                f"Image files: {wallpaper['image_count']}",
                f"Current image decoded: {'yes' if wallpaper['image_decodes'] else 'no'}",
                f"Palette matches current image: {'yes' if wallpaper['palette_matches_current_image'] else 'no'}",
                f"Accent hues allowed: {'yes' if wallpaper['accent_hues_allowed'] else 'no'}",
            ]
            consumers = wallpaper.get("consumers", {})
            for name, status in consumers.items():
                if isinstance(status, dict):
                    state = "OK" if status.get("matches_accent") else ("not installed" if not status.get("required", True) else "needs attention")
                    lines.append(f"{name}: {state}")
            for blocker in live.get("blockers", []):
                lines.append(f"Session blocker: {blocker}")
            for blocker in wallpaper.get("blockers", []):
                lines.append(f"Wallpaper blocker: {blocker}")
            if live["status"] == "ready_for_manual_visual_acceptance" and wallpaper["status"] == "ready":
                lines.insert(0, "READY — live interfaces and saved wallpaper palette are consistent.")
            else:
                lines.insert(0, "NOT READY — resolve the items below before visual acceptance.")
            self.live_check_label.set_text("\n".join(lines))
            self.status_text("Read-only live checks complete; the desktop was not changed.")
        except Exception as exc:
            self.live_check_label.set_text(f"Live checks could not complete: {exc}")
            self.status_text("Live acceptance diagnostics failed without changing desktop state.")
    def choose_folder(self,*_args):
        Gtk=self.Gtk; chooser=Gtk.FileChooserNative.new("Choose wallpaper folder",self.window,Gtk.FileChooserAction.SELECT_FOLDER,"Select folder","Cancel")
        chooser.connect("response",self.folder_response); self.chooser=chooser; chooser.show()
    def folder_response(self,chooser,response):
        if response==self.Gtk.ResponseType.ACCEPT:
            selected=chooser.get_file(); value=selected.get_path() if selected else ""
            try:
                folder=engine.validate_folder(value)
                prefs=dict(self.prefs,folder=str(folder),current="",history=[],next_change=0,last_error="")
                self.prefs=engine.save_preferences(prefs); self.refresh(); self.status_text("Folder selected. Images were not changed.")
            except engine.WallpaperError as exc: self.status_text(str(exc))
        chooser.destroy(); self.chooser=None
    def clear_folder(self,*_args):
        try:
            self.prefs=engine.clear_folder()
            self.load_controls()
            self.refresh()
            self.status_text("Folder cleared and rotation paused. The current desktop wallpaper remains displayed.")
        except (engine.WallpaperError,OSError) as exc:
            self.status_text(f"Could not clear folder: {exc}")
    def rescan(self,*_args):
        self.prefs=engine.load_preferences()
        self.refresh(); self.status_text(f"Folder scan complete: {len(self.images)} image file(s).")
    def _control_preferences(self):
        values=(300,600,900,1800,3600); index=self.interval.get_selected()
        seconds=values[index] if index<len(values) else self.custom.get_value_as_int()*60
        return {"interval_seconds":seconds,"order":"sequential" if self.order.get_selected()==0 else "random"}
    def save_options(self,*_args):
        prefs=dict(self.prefs,**self._control_preferences())
        if prefs["active"]: prefs["next_change"]=0
        try:
            self.prefs=engine.save_preferences(prefs)
            if self.prefs["active"]: self.prefs=engine.set_rotation_active(True)
            self.update_schedule_label()
            self.status_text("Wallpaper settings saved.")
        except (engine.WallpaperError,OSError) as exc: self.status_text(f"Could not save: {exc}")
    def rotate(self,direction):
        try:
            self.prefs=engine.rotate(direction); self.refresh(); self.status_text("Wallpaper changed; safe accents updated.")
        except (engine.WallpaperError,OSError) as exc: self.status_text(str(exc))
    def next(self,*_args): self.rotate("next")
    def previous(self,*_args): self.rotate("previous")
    def toggle_rotation(self,*_args):
        try:
            was_active=bool(self.prefs["active"])
            self.prefs=engine.save_preferences(dict(self.prefs,**self._control_preferences()))
            self.prefs=engine.set_rotation_active(not was_active); self.load_controls(); self.refresh()
            self.status_text("Rotation started." if self.prefs["active"] else "Rotation paused.")
        except (engine.WallpaperError,OSError) as exc: self.status_text(f"Rotation state unchanged: {exc}")

def main():
    try: return WallpaperApplication().app.run([])
    except RuntimeError as exc:
        print(f"Wallpaper could not start: {exc}",file=sys.stderr); return 1
if __name__=="__main__": raise SystemExit(main())
