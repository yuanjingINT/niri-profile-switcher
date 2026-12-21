#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess as sp
import sys
import time

HERE=Path(__file__).resolve().parent
loader=importlib.machinery.SourceFileLoader("switcher",str(HERE/"niri-profile-switcher"))
spec=importlib.util.spec_from_loader("switcher",loader)
sw=importlib.util.module_from_spec(spec)
loader.exec_module(sw)
live=sw.live
ORIGINS={name:HERE/"examples"/name for name in ("North","Signal")}
PROFILES={k:k for k in ORIGINS}

def wait(fn,n=85):
    for _ in range(n):
        v=fn()
        if v:return v
        time.sleep(.12)
    raise RuntimeError("wait timed out")

def shell(argv,check=True):
    return sp.run(argv,capture_output=True,check=check,text=True,timeout=6).stdout

def gtk_nested():
    store=sw.Store()
    ids={k:store.add(PROFILES[k],root,[x.name for x in root.iterdir()])["id"] for k,root in ORIGINS.items()}
    for k,id in ids.items():
        root,_=store.get(id)
        assert live.recipe_for(root/"files")=="portable"
    store.apply(ids["North"],True)
    with (Path.home()/"niri.log").open("w") as log:
        proc=sp.Popen(["/usr/bin/niri","--config",str(store.config/"niri/config.kdl")],stdout=log,stderr=log,start_new_session=True)
        fc=None
        try:
            runtime=Path(os.environ["XDG_RUNTIME_DIR"])
            os.environ["NIRI_SOCKET"]=str(wait(lambda:next(iter(runtime.glob(f"*{proc.pid}.sock")),None)))
            os.environ["WAYLAND_DISPLAY"]=wait(lambda:next((x.name for x in runtime.glob("wayland-*") if x.is_socket()),None))
            os.environ["GDK_BACKEND"]="wayland"
            import gi
            gi.require_version("Gtk","3.0")
            from gi.repository import Gtk,GLib

            n=lambda *args: json.loads(shell(["niri","msg","--json",*args]))
            layers=lambda:[x["namespace"] for x in n("layers")]
            view=lambda:live.joined_view(n("outputs"),n("layers"))
            wait(lambda:live.Session.present("portable",view()))
            fc=sp.Popen(["/usr/bin/fcitx5","--disable=all","--enable=wayland"],stdout=sp.DEVNULL,stderr=sp.DEVNULL,start_new_session=True)
            shell(["niri","msg","action","spawn","--","foot","-a","preserved-orbit-window"])
            app_window=wait(lambda:next((x["id"] for x in n("windows") if x["app_id"]=="preserved-orbit-window"),None))
            assert fc.poll() is None
            old_pid=fc.pid
            phases=[("Signal",False),("North",False),("Signal",True)]
            cursor=[0]; pending=[False]; error=[]; ticks=[0]
            start_orig=live.Session.start
            injected=[False]
            def test_start(self,kind):
                start_orig(self,kind)
                if injected[0] and kind=="portable":
                    raise live.LiveError("注入的面板握手失败")
            live.Session.start=test_start
            def verify(k):
                assert live.Session.present("portable",view()),layers()
                assert app_window in {x["id"] for x in n("windows")}
                assert fc.poll() is None and fc.pid==old_pid
                assert (store.config/"wallpapers/scene.png").read_bytes()==(ORIGINS[k]/"wallpapers/scene.png").read_bytes()
                fuzzel=sp.Popen(["fuzzel"],stdout=sp.DEVNULL,stderr=sp.DEVNULL,env=dict(os.environ,GDK_BACKEND="wayland"))
                try:
                    wait(lambda:any(x["namespace"] in ("launcher","fuzzel") for x in n("layers")))
                finally:
                    fuzzel.terminate()
                    fuzzel.wait(timeout=3)
                print(f"actual GTK + Niri: {k}, unique Bar/Dock/wallpaper, same open Foot ID and Fcitx PID",flush=True)
            def children(w):
                yield w
                if isinstance(w,Gtk.Container):
                    for child in w.get_children():yield from children(child)
            def drive():
                ticks[0]+=1
                try:
                    if ticks[0]>320:raise AssertionError("GUI timed out")
                    allwin=[w for w in Gtk.Window.list_toplevels() if w.get_visible()]
                    win=next((w for w in allwin if isinstance(w,Gtk.ApplicationWindow)),None)
                    if not win:return True
                    dialog=next((d for d in allwin if isinstance(d,Gtk.MessageDialog)),None)
                    if cursor[0]==len(phases):
                        assert not dialog
                        win.close();return False
                    kind,fail=phases[cursor[0]]
                    ws=list(children(win))
                    if not pending[0]:
                        box=next(w for w in ws if isinstance(w,Gtk.ListBox))
                        row=next(r for r in box.get_children() if r.pid==ids[kind])
                        box.select_row(row)
                        btn=next(w for w in ws if isinstance(w,Gtk.Button) and w.get_label()=="立即切换")
                        assert btn.get_sensitive()
                        pending[0]=True
                        injected[0]=fail
                        GLib.idle_add(btn.clicked)
                    elif fail and dialog:
                        desc=dialog.get_property("secondary-text")
                        assert "已恢复原桌面" in desc,desc
                        assert "注入的面板握手失败" in desc,desc
                        verify("North")
                        assert store.active()["profile"]==ids["North"]
                        print("failure rollback restored prior on-disk profile + actual layers without closing Foot/Fcitx",flush=True)
                        cursor[0]+=1; pending[0]=False
                        dialog.response(Gtk.ResponseType.CLOSE)
                    elif dialog:
                        raise AssertionError(dialog.get_property("secondary-text"))
                    elif not fail and any(isinstance(w,Gtk.Label) and w.get_text().startswith("已立即切换") for w in ws):
                        assert store.active()["profile"]==ids[kind]
                        verify(kind)
                        cursor[0]+=1; pending[0]=False
                    return True
                except Exception as e:
                    error.append(e)
                    for d in Gtk.Window.list_toplevels():
                        if isinstance(d,Gtk.Dialog):d.response(Gtk.ResponseType.CANCEL)
                        elif isinstance(d,Gtk.ApplicationWindow):d.close()
                    return False
            GLib.timeout_add(120,drive)
            code=sw.gui(store)
            if error:raise error[0]
            assert code==0 and cursor[0]==3
        finally:
            for p in (fc,proc):
                if p:
                    try:os.killpg(p.pid,signal.SIGTERM)
                    except ProcessLookupError:pass
                    try:p.wait(timeout=3)
                    except sp.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL)

if __name__=="__main__":gtk_nested()

