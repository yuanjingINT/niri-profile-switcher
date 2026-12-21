#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
"""Actual GTK dependency prompt; a stub binary, never the real package manager."""
from pathlib import Path
import importlib.machinery, importlib.util, json, os, subprocess, sys
import gi
gi.require_version("Gtk","3.0")
from gi.repository import Gtk,GLib
HERE=Path(__file__).resolve().parent
loader=importlib.machinery.SourceFileLoader("switcher",str(HERE/"niri-profile-switcher"))
spec=importlib.util.spec_from_loader("switcher",loader)
sw=importlib.util.module_from_spec(spec);loader.exec_module(sw)
lib=sw.live; store=sw.Store()
origin=HERE/"examples/North"
p=store.add("Orbit",origin,[x.name for x in origin.iterdir()])
assert lib.recipe_for(store.get(p["id"])[0]/"files")=="portable"
orig=lib.install_official
fedora="--fedora" in sys.argv
expected=["mako","waybar"] if fedora else ["extra/noctalia","extra/waybar"]
installed=[False]
scenario=[0]
counter=Path.home()/"fake-package-log.jsonl"
stub=Path.home()/"fake-pacman"
stub.write_text('#!/usr/bin/python3\nimport json, os,sys\nwith open(os.path.join(os.environ["HOME"],"fake-package-log.jsonl"),"a") as f: f.write(json.dumps(sys.argv[2:])+"\\n")\nraise SystemExit(int(sys.argv[1]))\n')
stub.chmod(0o700)
def fake_runner(cmd):
    rc=1 if scenario[0]==1 else 0
    result=subprocess.run([str(stub),str(rc),*cmd],check=False,timeout=3).returncode
    if result==0: installed[0]=True
    return result
def fake_install(pkgs,confirmed,**kwargs):
    return orig(pkgs,confirmed,runner=fake_runner,arch=not fedora,**kwargs,which=lambda p:p in ["/usr/bin/pkexec","/usr/bin/foot"],candidate=lambda pkg,arch:pkg in expected,machine="x86_64")
lib.install_official=fake_install
lib.arch_local=lambda:True
lib.distro_install=lambda kind:("fedora","Fedora 官方仓库") if fedora else ("arch","Arch 官方仓库")
lib.dependency_plan=lambda kind:[] if installed[0] else ([("Mako","extra/mako"),("Waybar","extra/waybar")] if fedora else [("Noctalia V5","extra/noctalia"),("Waybar","extra/waybar")])
switched=[]
class FakeSession:
    def __init__(self,s): pass
    def switch(self,pid):
        assert installed[0]
        switched.append(pid)
lib.Session=FakeSession
for selection,confirmed,arch in [(("aur/evil",),True,True),(("extra/noctalia",),False,True),(("extra/noctalia",),True,False)]:
    try:orig(selection,confirmed,runner=lambda x:(_ for _ in ()).throw(AssertionError()),arch=arch,which=lambda _:True)
    except lib.LiveError:pass
    else:raise AssertionError("unsafe input accepted")
progress=[False,False]
ticks=[0]
failure=[]
def traverse(w):
    yield w
    if isinstance(w,Gtk.Container):
        for x in w.get_children():yield from traverse(x)
def drive():
    ticks[0]+=1
    try:
        assert ticks[0]<170,scenario
        ws=[w for w in Gtk.Window.list_toplevels() if w.get_visible()]
        win=next((w for w in ws if isinstance(w,Gtk.ApplicationWindow)),None)
        if not win:return True
        dialogs=[w for w in ws if isinstance(w,Gtk.MessageDialog)]
        if scenario[0]>=3:
            assert switched==[p["id"]]
            lines=[json.loads(l) for l in counter.read_text().splitlines()]
            assert len(lines)==2
            prefix=["/usr/bin/foot","--app-id=niri-switcher-dependencies","-e","/usr/bin/pkexec"]
            command=(["/usr/bin/dnf5",*lib.FEDORA_OPTIONS,*lib.FEDORA_TRANS,"install","--"] if fedora else ["/usr/bin/pacman","-S","--needed","--"])+expected
            assert all(x==prefix+command for x in lines),lines
            assert store.active()["profile"] is None
            print("Actual GTK dependency prompt: cancel never invokes stub; failed stub never switches; success rechecks dependencies before switch; exact official command only.",flush=True)
            win.close(); return False
        if not progress[0]:
            btn=next(w for w in traverse(win) if isinstance(w,Gtk.Button) and w.get_label()=="立即切换")
            progress[0]=True; GLib.idle_add(btn.clicked)
        elif not progress[1] and dialogs:
            d=dialogs[0]
            assert "官方依赖" in d.get_property("text")
            label=d.get_property("secondary-text")
            assert all(pkg in label for pkg in expected)
            assert ("Fedora 官方" in label) if fedora else ("Arch 官方" in label)
            progress[1]=True
            d.response(Gtk.ResponseType.CANCEL if scenario[0]==0 else Gtk.ResponseType.OK)
        elif progress[1] and scenario[0]==0 and not dialogs:
            assert not switched and not counter.exists()
            scenario[0]+=1;progress[:]=[False,False]
        elif progress[1] and scenario[0]==1 and dialogs:
            assert "桌面保持原样" in dialogs[0].get_property("secondary-text")
            assert not switched
            dialogs[0].response(Gtk.ResponseType.CLOSE)
            scenario[0]+=1;progress[:]=[False,False]
        elif scenario[0]==2 and switched:
            scenario[0]+=1
        return True
    except Exception as e:
        failure.append(e)
        for w in Gtk.Window.list_toplevels():
            if isinstance(w,Gtk.Dialog):w.response(Gtk.ResponseType.CANCEL)
            elif isinstance(w,Gtk.ApplicationWindow):w.close()
        return False
GLib.timeout_add(95,drive)
assert sw.gui(store)==0
if failure:raise failure[0]
assert scenario[0]==3

