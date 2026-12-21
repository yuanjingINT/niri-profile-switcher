# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
"""Live Niri switch for explicitly verified configuration profiles."""
import contextlib
import hashlib
import json
import os
import platform
import tempfile
from pathlib import Path
from dataclasses import dataclass
import queue
import re
import select
import shutil
import signal
import socket
import stat
import struct
import subprocess
import threading
import time
import uuid

class LiveError(Exception):
    pass

REQUIRED = {
 "portable": {
  "niri":("extra/niri","exec","niri"), "waybar":("extra/waybar","exec","waybar"),
  "mako":("extra/mako","exec","mako"), "fuzzel":("extra/fuzzel","exec","fuzzel"),
  "foot":("extra/foot","exec","foot"), "fish":("extra/fish","exec","fish"),
  "swaybg":("extra/swaybg","exec","swaybg"),
 },
 "orbit": {
  "niri":("extra/niri","exec","niri"), "waybar":("extra/waybar","exec","waybar"),
  "mako":("extra/mako","exec","mako"), "fuzzel":("extra/fuzzel","exec","fuzzel"),
  "foot":("extra/foot","exec","foot"), "fish":("extra/fish","exec","fish"),
  "starship":("extra/starship","exec","starship"), "fastfetch":("extra/fastfetch","exec","fastfetch"),
  "GTK Wayland Dock":("extra/gtk-layer-shell","file","/usr/lib/libgtk-layer-shell.so.0"),
  "libpng":("extra/libpng","file","/usr/lib/libpng16.so.16"),
 },
 "nyxuri": {
  "niri":("extra/niri","exec","niri"), "Noctalia V5":("extra/noctalia","exec","noctalia"),
  "Kitty":("extra/kitty","exec","kitty"), "Nautilus":("extra/nautilus","exec","nautilus"),
  "fish":("extra/fish","exec","fish"), "starship":("extra/starship","exec","starship"),
  "fastfetch":("extra/fastfetch","exec","fastfetch"),
 },
}
# Fedora automatic dependencies are limited to the audited public sample stack.
# Private native binaries and local profiles are not provisioned on Fedora.
FEDORA_SAMPLE_PACKAGES={entry[0].split("/",1)[1] for entry in REQUIRED["portable"].values()}
FEDORA_OPTIONS=["--repo=fedora","--repo=updates","--setopt=fedora.gpgcheck=1","--setopt=updates.gpgcheck=1"]
FEDORA_TRANS=["--setopt=install_weak_deps=False","--setopt=assumeyes=False","--setopt=assumeno=False"]
FEDORA_ATOMIC={"silverblue","kinoite","sericea","onyx","sway-atomic","budgie-atomic",
               "cosmic-atomic","atomic","coreos","iot"}
LAYERS={"portable":{"top","dock","wallpaper"}, "orbit":{"waybar","rise-dock","wallpaper"},
        "nyxuri":{"noctalia-bar-bar","noctalia-dock","noctalia-wallpaper"}}
PANEL_NAMES=set().union(*LAYERS.values())
BIN_NAMES={"waybar","mako","rise-dock","orbit-wall","noctalia","swaybg"}

def fingerprint(root):
    """Exact imports only, independent of path and profile record name."""
    root=Path(root)
    digest=hashlib.sha256()
    size=0
    files=0
    for p in sorted(root.rglob("*")):
        kind=p.lstat()
        if stat.S_ISDIR(kind.st_mode):
            continue
        if not stat.S_ISREG(kind.st_mode):
            raise LiveError("实时适配不接受额外链接或特殊文件。")
        files+=1
        size+=kind.st_size
        if size>16*1024*1024 or files>1000:
            raise LiveError("配置不在已验收的实时适配范围。")
        digest.update(str(p.relative_to(root)).encode()+b"\0")
        digest.update(bytes([bool(kind.st_mode&stat.S_IXUSR)]))
        digest.update(kind.st_size.to_bytes(8,"big"))
        digest.update(p.read_bytes())
    return digest.hexdigest()

def recipes(data=None):
    """Only ship fingerprints of the original public examples.

    Optional local attestations are private, explicit, and never read from
    imported archives. They can select only predefined session adapters.
    """
    try:
        baseline=json.loads(Path(__file__).with_name("sample-live-recipes.json").read_text())
    except (OSError,ValueError):
        baseline={}
    if data is None:
        return baseline
    local=Path(data)/"local-live-recipes.json"
    try:
        fd=os.open(local,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as handle:
            info=os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_size>64*1024:
                return baseline
            override=json.loads(handle.read(64*1024+1))
        if not isinstance(override,dict):
            return baseline
        valid=lambda token:isinstance(token,str) and bool(re.fullmatch("[0-9a-f]{64}",token))
        merged=dict(baseline.get("profiles",{}))
        for token,kind in override.get("profiles",{}).items():
            if valid(token) and isinstance(kind,str) and kind in REQUIRED:
                merged.setdefault(token,kind)
        entry={k:list(v) for k,v in baseline.get("entry_points",{}).items()}
        for kind,ids in override.get("entry_points",{}).items():
            if kind in REQUIRED and isinstance(ids,list):
                entry.setdefault(kind,[]).extend(x for x in ids if valid(x))
        orbit_bin={k:v for k,v in override.get("orbit_bin",{}).items()
                   if k in ("rise-dock","orbit-wall") and valid(v)}
        return {"profiles":merged,"entry_points":entry,"orbit_bin":orbit_bin,
                "orbit_wallpaper":override.get("orbit_wallpaper") if valid(override.get("orbit_wallpaper")) else None}
    except (OSError,ValueError,AttributeError,TypeError):
        return baseline

def recipe_for(root):
    try:
        root=Path(root)
        match=recipes(root.parents[2]).get("profiles",{}).get(fingerprint(root))
        return match if match in REQUIRED else None
    except (LiveError,OSError,IndexError):
        return None


def digest_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def operating_system(path=Path("/etc/os-release")):
    try:
        wanted={"ID","VERSION_ID","VARIANT_ID"}
        fields={}
        for line in path.read_text().splitlines():
            key, sep, value=line.partition("=")
            if sep and key in wanted:
                if key in fields:
                    return {}
                fields[key]=value.strip().strip("\"'")
        return fields
    except (OSError,UnicodeError):
        return {}

def arch_local():
    return operating_system().get("ID")=="arch"

def distro_install(kind, os_info=None, ostree=None, arch=None):
    info=operating_system() if os_info is None else os_info
    if info.get("ID")=="arch":
        return "arch","Arch 官方仓库"
    if info.get("ID")!="fedora":
        raise LiveError("此系统没有受支持的自动依赖安装。请使用发行版的官方包管理器；桌面未切换。")
    var=info.get("VARIANT_ID","")
    ostree=Path("/run/ostree-booted").exists() if ostree is None else ostree
    if ostree or var in FEDORA_ATOMIC or "bootc" in var:
        raise LiveError("Fedora Atomic 不使用 DNF 修改宿主。请先按该变体文档处理依赖；桌面未切换。")
    arch=platform.machine() if arch is None else arch
    if info.get("VERSION_ID") not in ("44","45") or arch not in ("x86_64","aarch64"):
        raise LiveError("Fedora 自动依赖仅支持 Fedora 44/45 x86_64 与 aarch64；请用发行版手动处理。")
    if kind!="portable":
        raise LiveError("Fedora 只为已验证的公开示例自动补 RPM。私有方案的依赖请手动安装；桌面未切换。")
    return "fedora","Fedora 官方 fedora/updates"

def display_dependencies(deps,backend):
    if backend=="fedora":
        return [(label,pkg.split("/",1)[-1]) for label,pkg in deps]
    return deps

def dependency_plan(kind, has=None):
    if kind not in REQUIRED:
        raise LiveError("尚无此配置的实时依赖适配。")
    def installed(k,n):
        if k=="file": return Path(n).is_file()
        command=shutil.which(n)
        if not command and n=="fastfetch":
            local=Path.home()/".local/bin/fastfetch"
            return local.is_file() and local.stat().st_uid==os.getuid() and os.access(local,os.X_OK)
        if n=="noctalia" and command:
            try:
                v=subprocess.run([command,"--version"],capture_output=True,text=True,timeout=3,check=True).stdout
                major=re.search(r"\bv([0-9]+)\.",v)
                return major is not None and int(major.group(1))>=5
            except (subprocess.SubprocessError,OSError):
                return False
        return command is not None
    has=has or installed
    return [(label,pkg) for label,(pkg,k,name) in REQUIRED[kind].items() if not has(k,name)]

def _fedora_repo_has(pkg,arch):
    proc=subprocess.run(["/usr/bin/dnf5","-q",*FEDORA_OPTIONS,"repoquery","--available",
                         f"--arch={arch},noarch","--queryformat","%{name}.%{arch}\\n","--",pkg],
                        capture_output=True,text=True,timeout=120)
    return proc.returncode==0 and bool({f"{pkg}.{arch}",f"{pkg}.noarch"} & set(proc.stdout.splitlines()))

def _ptyxis_run(command):
    # Ptyxis can separate from the caller. Require an actual completion receipt:
    # window exit / a successful launcher is not package transaction success.
    with tempfile.TemporaryDirectory(prefix="niriswitch-dnf-") as temp:
        data=Path(temp)/"result"
        wrapper='result="$1"; shift; "$@"; status=$?; (umask 077; printf "%s\\n" "$status" > "$result"); exit "$status"'
        proc=subprocess.Popen(["/usr/bin/ptyxis","--standalone","--","/usr/bin/sh","-c",wrapper,
                               "niri-switcher-dnf",str(data),*command])
        deadline=time.monotonic()+900
        detached_deadline=None
        while time.monotonic()<deadline:
            if data.is_file():
                try:
                    return int(data.read_text().strip())
                except (OSError,ValueError):
                    pass
            code=proc.poll()
            if code not in (0,None):
                return code
            if code==0 and detached_deadline is None:
                detached_deadline=time.monotonic()+2
            if detached_deadline is not None and time.monotonic()>detached_deadline:
                return 1
            time.sleep(.18)
        raise LiveError("未确认终端安装结果；桌面保持原样。")

def install_official(packages, confirmed=False, runner=None, arch=None, which=None,
                     backend=None, kind=None, candidate=None, machine=None):
    packages=sorted(set(packages))
    if not packages: return
    if not confirmed:
        raise LiveError("未授权安装依赖，桌面保持原样。")
    if backend is None:
        if arch is False:
            raise LiveError("Arch 官方后端不可用；未切换桌面。")
        if arch is True or arch_local():
            backend="arch"
        else:
            backend=distro_install(kind)[0]
    if backend not in ("arch","fedora"):
        raise LiveError("未知的官方软件源后端；未切换桌面。")
    if runner is None:
        active,_=distro_install(kind)
        if active!=backend:
            raise LiveError("系统类型变化；不安装任何依赖。")
    if backend=="fedora":
        architecture=machine or platform.machine()
        if architecture not in ("x86_64","aarch64") or kind!="portable":
            raise LiveError("这套 Fedora 配置不支持自动补依赖。")
        if not set(packages).issubset(FEDORA_SAMPLE_PACKAGES):
            raise LiveError("只接受已核对的 Fedora 官方示例 RPM。")
        verify=candidate or (_fedora_repo_has if runner is None else None)
        if verify is not None:
            for pkg in packages:
                if not verify(pkg,architecture):
                    raise LiveError(f"Fedora 官方仓库没有匹配的 {pkg} ；未切换桌面。")
        native=["/usr/bin/dnf5",*FEDORA_OPTIONS,*FEDORA_TRANS,"install","--",*packages]
    else:
        allowed={m[0] for spec in REQUIRED.values() for m in spec.values()}
        if not set(packages).issubset(allowed):
            raise LiveError("不允许配置档安装未登记的包。")
        if runner is None:
            for pkg in packages:
                check=subprocess.run(["/usr/bin/pacman","-Si",pkg],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=8)
                if check.returncode:
                    raise LiveError(f"本机官方仓库索引中没有 {pkg}，未切换桌面。")
        native=["/usr/bin/pacman","-S","--needed","--",*packages]
    executable=which or shutil.which
    choices=[("/usr/bin/foot",["--app-id=niri-switcher-dependencies","-e"]),
             ("/usr/bin/kitty",["--class","niri-switcher-dependencies"]),
             ("/usr/bin/gnome-terminal",["--wait","--"]),
             ("/usr/bin/konsole",["--nofork","-e"]),
             ("/usr/bin/xterm",["-e"])]
    auth=next((helper for helper in ("/usr/bin/pkexec","/usr/bin/sudo") if executable(helper)),None)
    term=next(((n,args) for n,args in choices if executable(n)),None)
    if not auth:
        raise LiveError("没有系统授权程序。请手动装依赖；未切换桌面。")
    if term:
        action=runner or (lambda cmd: subprocess.run(cmd,check=False,timeout=900).returncode)
        rc=action([term[0],*term[1],auth,*native])
    elif runner is None and backend=="fedora" and executable("/usr/bin/ptyxis"):
        rc=_ptyxis_run([auth,*native])
    else:
        raise LiveError("没有可安全等待结果的终端。请用发行版安装器手动补依赖；未切换桌面。")
    if rc:
        raise LiveError("系统安装未完成或被取消；桌面保持原样。")

class Events:
    def __init__(self, niri):
        self.queue=queue.Queue(maxsize=24)
        self.failed=False
        self.proc=subprocess.Popen([niri,"msg","--json","event-stream"],stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL,text=True)
        self.thread=threading.Thread(target=self._read,daemon=True)
        self.thread.start()
        if not self.ack():
            self.close()
            raise LiveError("未读到 Niri 配置加载确认。")
    def _read(self):
        try:
            for line in self.proc.stdout:
                obj=json.loads(line).get("ConfigLoaded")
                if isinstance(obj,dict):
                    self.queue.put_nowait(obj.get("failed") is False)
        except (ValueError, OSError, queue.Full):
            pass
        finally:
            self.failed=True
    def ack(self):
        try:
            return self.queue.get(timeout=2.8) is True
        except queue.Empty:
            return False
    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=.8)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=1)
        self.thread.join(timeout=1)

class Process:
    """Signal only pinned PIDs whose expected binary/session were checked."""
    def __init__(self,pid,name,argv,env):
        self.pid=pid; self.name=name; self.argv=argv; self.env=env
        self.fd=os.pidfd_open(pid)
    def close(self):
        if self.fd is not None:
            os.close(self.fd); self.fd=None
    def stop(self):
        try: signal.pidfd_send_signal(self.fd,signal.SIGTERM)
        except ProcessLookupError: return
        poll=select.poll(); poll.register(self.fd, select.POLLIN)
        if not poll.poll(2200):
            raise LiveError(f"{self.name} 还在退出；不会强行关闭。")

def proc_env(base, keys):
    # Only called after path and executable allowlisting; keep only needed fields.
    f=base/"environ"
    with f.open("rb") as fd:
        body=fd.read(128*1024)
    out={}
    for item in body.split(b"\0"):
        key,_,val=item.partition(b"=")
        if key in keys:
            out[key.decode()]=os.fsdecode(val)
    return out

@dataclass(frozen=True)
class LayerView:
    outputs: frozenset[str]
    surfaces: tuple[tuple[str,str], ...]


def joined_view(outputs, layers):
    if not isinstance(outputs,dict) or not isinstance(layers,list):
        raise LiveError("Niri 输出或图层记录格式不正确。")
    enabled=frozenset(name for name, value in outputs.items()
                      if isinstance(value,dict) and value.get("logical") is not None
                      and value.get("current_mode") is not None)
    if not enabled or not all(isinstance(name,str) and name for name in enabled):
        raise LiveError("未检测到正在使用的显示输出。")
    seen=[]
    for item in layers:
        if not isinstance(item,dict) or not isinstance(item.get("namespace"),str):
            raise LiveError("Niri 图层记录不完整。")
        if item["namespace"] not in PANEL_NAMES:
            continue
        output=item.get("output")
        if not isinstance(output,str) or output not in enabled:
            raise LiveError("受管图层在未知或未启用的输出上，未切换。")
        seen.append((output,item["namespace"]))
    return LayerView(enabled,tuple(seen))


class Session:
    def __init__(self, store, readonly=False):
        self.store=store
        self.readonly=readonly
        self.niri="/usr/bin/niri"
        env=os.environ
        path=env.get("NIRI_SOCKET")
        display=env.get("WAYLAND_DISPLAY")
        run=env.get("XDG_RUNTIME_DIR")
        if not path or not run or not display:
            raise LiveError("不是受支持的 Niri 图形会话。")
        self.sock=Path(path)
        self.runtime=Path(run).resolve(strict=True)
        root=self.runtime.stat()
        st=self.sock.lstat()
        if (not self.sock.is_absolute() or self.sock.parent!=self.runtime or not stat.S_ISSOCK(st.st_mode)
                or st.st_uid!=os.getuid() or root.st_uid!=os.getuid() or root.st_mode&0o077):
            raise LiveError("Niri 套接字不是本会话的私有连接。")
        self.socket_identity=(st.st_dev,st.st_ino)
        self.display=display
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
            sock.settimeout(1)
            sock.connect(str(self.sock))
            pid,uid,_=struct.unpack("3i",sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        self.niri_proc=Path("/proc")/str(pid)
        niri_exe=Path(os.readlink(self.niri_proc/"exe")).resolve()
        if uid!=os.getuid() or niri_exe!=Path(self.niri).resolve() or not hasattr(os,"pidfd_open"):
            raise LiveError("当前 Niri 进程的身份无法核实。")
        self.state_dir=self.runtime/f"niri-switcher-{pid}-{st.st_ino}"
        if not readonly:
            self.state_dir.mkdir(mode=0o700,exist_ok=True)
        if os.path.lexists(self.state_dir):
            private=self.state_dir.lstat()
            if not stat.S_ISDIR(private.st_mode) or private.st_uid!=os.getuid() or private.st_mode&0o077:
                raise LiveError("切换临时目录不是当前用户的私有目录。")
        self.state_file=self.state_dir/"session.json"
        self.proc_pins=[]
        self.children=[]

    def run(self, argv, **kw):
        return subprocess.run(argv,check=True,capture_output=True,text=True,timeout=4,**kw).stdout

    def layers(self):
        st=self.sock.lstat()
        if (st.st_dev,st.st_ino)!=self.socket_identity:
            raise LiveError("Niri 会话改变，已停止操作。")
        current=lambda:json.loads(self.run([self.niri,"msg","--json","outputs"]))
        before=current()
        observed=json.loads(self.run([self.niri,"msg","--json","layers"]))
        after=current()
        if before!=after:
            raise LiveError("检测到显示器配置正在变化；没有接管当前桌面。")
        return joined_view(before,observed)

    def settings(self):
        if not self.state_file.is_file(): return {}
        data=json.loads(self.state_file.read_text())
        if isinstance(data,dict): return data
        raise LiveError("切换器会话记录损坏。")

    def adopted(self,layers):
        saved=self.settings()
        if saved:
            kind=saved.get("kind")
            if kind in LAYERS and self.present(kind,layers):
                path=Path(saved["config"])
                if path.is_relative_to(self.state_dir) and path.is_file():
                    return kind,path
            raise LiveError("检测到桌面组件已在切换器外另行更改，请先重新登录。")
        kinds=[k for k in LAYERS if self.present(k,layers)]
        if len(kinds)!=1:
            names="、".join(sorted(layers.outputs))
            raise LiveError(f"当前桌面的图层在 {names} 上有缺失、重复或混用；保持原状。")
        path=self.store.config/"niri/config.kdl"
        try:
            args=[os.fsdecode(x) for x in (self.niri_proc/"cmdline").read_bytes().split(b"\0") if x]
            env=proc_env(self.niri_proc,{b"NIRI_CONFIG"})
            supplied=next((args[i+1] for i,x in enumerate(args[:-1]) if x in ("--config","-c")),None)
            supplied=supplied or next((x.split("=",1)[1] for x in args if x.startswith("--config=")),None) or env.get("NIRI_CONFIG")
            if supplied and Path(supplied).resolve()!=path.resolve():
                raise LiveError("Niri 从其他配置文件启动，未改动。")
            raw=digest_file(path)
            approved=recipes(self.store.data).get("entry_points",{}).get(kinds[0],[])
            if raw not in approved:
                raise LiveError("当前 Niri 主配置与已验收版本不同，未接管正在运行的桌面。")
            return kinds[0],path
        except OSError as exc:
            raise LiveError("无法确认初始 Niri 配置来源。") from exc

    @staticmethod
    def present(kind,layers):
        wanted=LAYERS[kind]
        expected={(output,role) for output in layers.outputs for role in wanted}
        return len(layers.surfaces)==len(expected) and set(layers.surfaces)==expected

    def wait_layers(self,kind,children=()):
        until=time.monotonic()+9
        while time.monotonic()<until:
            if any(p.poll() is not None for p in children):
                raise LiveError("创建的面板、壁纸或桌面外壳提前退出。")
            ls=self.layers()
            if self.present(kind,ls):
                return
            time.sleep(.085)
        raise LiveError("未确认新顶栏、Dock 和壁纸三者均就绪。")

    def identify(self,old_kind):
        expected={"portable":{"waybar","mako","swaybg"},
                  "orbit":{"waybar","mako","rise-dock","orbit-wall"}, "nyxuri":{"noctalia"}}[old_kind]
        attest=recipes(self.store.data)
        approved=attest.get("orbit_bin",{})
        pets=[]
        try:
            for base in Path("/proc").iterdir():
                if not base.name.isdigit(): continue
                try:
                    if base.stat().st_uid!=os.getuid(): continue
                    target=Path(os.readlink(base/"exe")).resolve()
                    name=target.name
                    if name not in expected: continue
                    if name in ("rise-dock","orbit-wall"):
                        choices={Path.home()/".local/bin"/name,self.store.config/"orbit-tools"/name}
                        if target not in [x.resolve() for x in choices] or digest_file(target)!=approved.get(name): continue
                    elif target!=Path("/usr/bin")/name:
                        continue
                    born=(base/"stat").read_text().rsplit(")",1)[1].split()[19]
                    e=proc_env(base,{b"NIRI_SOCKET",b"WAYLAND_DISPLAY",b"NOCTALIA_CONFIG_HOME",
                                     b"NOCTALIA_STATE_HOME",b"XDG_CONFIG_HOME",b"MALLOC_ARENA_MAX"})
                    if e.get("NIRI_SOCKET")!=str(self.sock) or e.get("WAYLAND_DISPLAY")!=self.display:continue
                    argv=[os.fsdecode(x) for x in (base/"cmdline").read_bytes().split(b"\0") if x]
                    if not argv:continue
                    if name=="orbit-wall":
                        if len(argv)!=2:continue
                        asset=Path(argv[1]).resolve()
                        allowed={Path.home()/"Pictures/Wallpapers/orbit-silver.png",
                                 self.store.config/"wallpapers/orbit-silver.png"}
                        if (not Path(argv[1]).is_absolute() or asset not in {x.resolve() for x in allowed}
                            or digest_file(asset)!=attest.get("orbit_wallpaper")):
                            continue
                    elif name=="swaybg":
                        if argv[1:]!=["-i",str(self.store.config/"wallpapers/scene.png"),"-m","fill"]:
                            continue
                    elif len(argv)!=1:
                        # Only the actually verified shell/component launch form
                        # can be restarted in a failed transaction.
                        continue
                    item=Process(int(base.name),name,[str(target),*argv[1:]],e)
                    if (Path(os.readlink(base/"exe")).resolve()!=target or (base/"stat").read_text().rsplit(")",1)[1].split()[19]!=born):
                        item.close(); continue
                    pets.append(item)
                except (OSError,ValueError,IndexError):
                    continue
            if sorted(x.name for x in pets)!=sorted(expected):
                raise LiveError("无法唯一识别当前顶栏、Dock、壁纸和通知的进程；未切换桌面。")
            self.proc_pins=pets
            return pets
        except BaseException:
            for p in pets:p.close()
            raise

    def launch(self, argv, env=None):
        with (self.state_dir/"components.log").open("ab") as log:
            return subprocess.Popen([str(x) for x in argv], stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                                    env=dict(os.environ,**(env or {})),start_new_session=True)
    def start(self,kind):
        p=self.store.config
        if kind=="portable":
            self.children.append(self.launch(["/usr/bin/waybar"]))
            self.children.append(self.launch(["/usr/bin/mako"]))
            self.children.append(self.launch(["/usr/bin/swaybg","-i",p/"wallpapers/scene.png","-m","fill"]))
        elif kind=="orbit":
            self.children.append(self.launch(["/usr/bin/waybar"],{"MALLOC_ARENA_MAX":"2"}))
            self.children.append(self.launch(["/usr/bin/mako"]))
            self.children.append(self.launch([p/"orbit-tools/rise-dock"]))
            self.children.append(self.launch([p/"orbit-tools/orbit-wall",p/"wallpapers/orbit-silver.png"]))
        else:
            nxt=Path(os.environ.get("XDG_STATE_HOME") or (Path.home()/".local/state"))/"niri-profile-switcher"/"nyxuri-noctalia"
            nxt.mkdir(mode=0o700,parents=True,exist_ok=True)
            self.children.append(self.launch(["/usr/bin/noctalia"],{"NOCTALIA_STATE_HOME":str(nxt)}))
        self.wait_layers(kind,self.children)
        if kind=="nyxuri":
            binary="/usr/bin/noctalia"
            current=self.run([binary,"msg","wallpaper-get"]).strip()
            if (not current or current=="/usr/share/noctalia/assets/noctalia-wallpaper.png"
                    or not Path(current).is_file()):
                folder=p/"wallpapers"
                candidates=[x for x in sorted(folder.iterdir()) if x.is_file() and not x.is_symlink()
                            and x.suffix.lower() in {".jpg",".jpeg",".png",".webp",".svg"}]
                if len(candidates)!=1:
                    raise LiveError("Noctalia 配方须提供一张明确的启动壁纸。")
                wallpaper=candidates[0]
                self.run([binary,"msg","wallpaper-set",str(wallpaper)])
                if self.run([binary,"msg","wallpaper-get"]).strip()!=str(wallpaper):
                    raise LiveError("新壁纸没有通过运行时复核。")

    def load(self, path):
        self.run([self.niri,"validate","--config",str(path)])
        event=Events(self.niri)
        try:
            if event.failed or not event.queue.empty():
                raise LiveError("检测到并发的 Niri 配置动作。")
            self.run([self.niri,"msg","action","load-config-file","--path",str(path)])
            if not event.ack() or event.failed or not event.queue.empty():
                raise LiveError("Niri 没有明确确认装入新配置。")
        finally:
            event.close()

    def _atomic_session(self,obj):
        tmp=self.state_dir/(".session-"+uuid.uuid4().hex)
        with tmp.open("x") as f:
            json.dump(obj,f)
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,self.state_file)

    def preflight(self,pid):
        view=self.layers()
        kind,old=self.adopted(view)
        target,_=self.store.get(pid)
        candidate=recipe_for(target/"files")
        if not candidate:
            raise LiveError("这套配置没有实时适配。")
        self.store.validate(target/"files")
        self.run([self.niri,"validate","--config",str(old)])
        pinned=self.identify(kind)
        try:
            return {"from":kind,"to":candidate,"outputs":sorted(view.outputs),
                    "validated":sorted(p.name for p in pinned),"missing":dependency_plan(candidate)}
        finally:
            for p in pinned:p.close()
            self.proc_pins=[]

    def switch(self,pid):
        if self.readonly:
            raise LiveError("此诊断实例只读。")
        s=self.store
        with s.lock():
            s.recover()
            root, profile=s.get(pid)
            new=recipe_for(root/"files")
            if not new:
                raise LiveError("这套配置没有通过实时适配，请使用预览及重登方式。")
            missing=dependency_plan(new)
            if missing:
                raise LiveError("依赖尚未满足，未更改桌面：" + "、".join(n for n,_ in missing))
            entry,rows=s.plan(pid)
            old,original=self.adopted(self.layers())
            if old==new and s.active().get("profile")==pid:
                return
            generation=self.state_dir/uuid.uuid4().hex
            generation.mkdir(mode=0o700)
            shutil.copytree(root/"files/niri",generation/"niri")
            selected=generation/"niri/config.kdl"
            self.run([self.niri,"validate","--config",str(selected)])
            self.run([self.niri,"validate","--config",str(original)])
            previous=s.active()
            previous_session=self.settings()
            stopped=[]
            committed=False
            touched=False
            pinned=self.identify(old)
            try:
                touched=True
                self.load(selected)
                for child in reversed(pinned):
                    child.stop()
                    stopped.append(child)
                self._wait_surfaces_gone()
                s._swap({n:root/"files"/n if n in entry["components"] else None for n,_ in rows},
                        {"profile":pid,"managed":entry["components"]},previous,True)
                committed=True
                self.start(new)
                self._atomic_session({"kind":new,"config":str(selected),"profile":pid})
            except BaseException as error:
                problems=[]
                for p in reversed(self.children):
                    if p.poll() is None:
                        p.terminate()
                        try:p.wait(timeout=2.2)
                        except subprocess.TimeoutExpired:problems.append("无法结束新面板")
                if committed:
                    try:s.undo_locked()
                    except Exception:problems.append("文件回退未确认")
                if touched:
                    try: self.load(original)
                    except Exception:problems.append("旧 Niri 配置回载未确认")
                for child in reversed(stopped):
                    try: self.launch(child.argv,child.env)
                    except OSError:problems.append("先前桌面组件未重启")
                try:self.wait_layers(old)
                except Exception:problems.append("旧面板或壁纸未恢复")
                if previous_session:
                    self._atomic_session(previous_session)
                elif self.state_file.exists():
                    self.state_file.unlink()
                raise LiveError(("切换失败；已恢复原桌面：" if not problems else "切换失败；"+ "、".join(problems)+"：")+str(error)) from error
            finally:
                for child in pinned:child.close()
        return entry

    def _wait_surfaces_gone(self):
        until=time.monotonic()+2.5
        while time.monotonic()<until:
            if not self.layers().surfaces:
                return
            time.sleep(.08)
        raise LiveError("有其他桌面面板仍在运行，未应用冲突配置。")

