#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
"""Isolated HOME plus intercepted privilege/package commands."""
import errno
import json
import os
from pathlib import Path
import pty
import select
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parent.parent

class ArchInstaller(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.scratch=Path(self.tmp.name)
        self.home=self.scratch/"home"
        self.home.mkdir(mode=0o700)
        self.config=self.home/".config"
        self.config.mkdir(mode=0o700)
        (self.config/"sentinel-kdl").write_text("existing layout remains")
        self.app=self.home/".local/share/niri-profile-switcher-app"
        self.menu=self.home/".local/share/applications/dev.niriswitch.Profiles.desktop"
        self.fake=self.scratch/"fake"
        self.fake.mkdir(mode=0o700)
        self.src=self.scratch/"source"
        self.src.mkdir(mode=0o700)
        for name in ("install-arch.sh","install-user.sh","live_switch.py","sample-live-recipes.json","README.md","VERSION","niri-profile-switcher"):
            shutil.copy2(ROOT/name,self.src/name)
        scripts=self.fake
        self.osrelease=scripts/"os-release"
        self.osrelease.write_text('NAME="Arch Linux"\nID=arch\n')
        runner=scripts/"pacman"
        runner.write_text("""#!/usr/bin/python3
import json,os,pathlib,sys
here=pathlib.Path(os.environ['TEST_FAKE'])
args=sys.argv[1:]
with (here/'calls').open('a') as f:f.write(json.dumps(args)+'\\n')
missing=set(os.environ.get('TEST_MISSING','').split())
installed=set((here/'installed').read_text().split()) if (here/'installed').exists() else set()
if args[:2]==['-Qq','--'] and len(args)==3:
    raise SystemExit(1 if args[2] in missing-installed else 0)
if args[:2]==['-Si','--'] and len(args)==3:
    raise SystemExit(1 if os.environ.get('TEST_REPO')=='bad' else 0)
if args[:3]==['-S','--needed','--'] and len(args)>3:
    if os.environ.get('TEST_INSTALL')=='bad': raise SystemExit(1)
    if os.environ.get('TEST_INSTALL')!='missing-after':
        (here/'installed').write_text(' '.join(x.split('/')[1] for x in args[3:]))
    raise SystemExit(0)
raise SystemExit(73)
""")
        auth=scripts/"sudo"
        auth.write_text("""#!/bin/sh
printf '%s\\n' authorization >> "$TEST_FAKE/auth"
if [ "${TEST_AUTH:-}" = deny ]; then exit 1; fi
exec "$@"
""".replace(r"\$","$"))
        for p in (runner,auth):p.chmod(0o700)
        env={"HOME":str(self.home),"XDG_CONFIG_HOME":str(self.config),
             "PATH":"/usr/bin","LANG":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1","TEST_FAKE":str(scripts)}
        self.env=env
        # Redirect system commands only in a throwaway source copy. The released
        # code has fixed absolute paths and no environment variable fake hooks.
        self.spec(self.src/"install-arch.sh",{
            "PACMAN":runner, "SUDO":auth,"PKEXEC":scripts/"nonexistent","OS_RELEASE":self.osrelease})
    def tearDown(self):
        self.assertEqual(list(p.name for p in self.config.iterdir()),["sentinel-kdl"])
        self.assertEqual((self.config/"sentinel-kdl").read_text(),"existing layout remains")
        self.tmp.cleanup()
    def spec(self,path,targets):
        content=path.read_text()
        for key,value in targets.items():
            lines=content.splitlines()
            assert sum(1 for l in lines if l.startswith(key+"="))==1
            content="\n".join(key+"="+str(value) if l.startswith(key+"=") else l for l in lines)+"\n"
        path.write_text(content)
    def calls(self):
        p=self.fake/"calls"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []
    def run_script(self,script,args=(),terminal=False,real=False,**extra):
        env=dict(self.env,**extra)
        exe=ROOT/script if real else self.src/script
        cmd=[str(exe),*args]
        if not terminal:
            p=subprocess.run(cmd,env=env,text=True,capture_output=True,timeout=8)
            return p.returncode,p.stdout+p.stderr
        pid,fd=pty.fork()
        if pid==0:
            os.execve(str(exe),cmd,env)
        output=bytearray()
        try:
            deadline=time.monotonic()+9
            while time.monotonic()<deadline:
                if not select.select([fd],[],[],.1)[0]:
                    continue
                try:data=os.read(fd,65536)
                except OSError as e:
                    if e.errno==errno.EIO:break
                    raise
                if not data:break
                output.extend(data)
            else:
                os.kill(pid,9);os.waitpid(pid,0);self.fail("installation simulation timed out")
            return os.waitstatus_to_exitcode(os.waitpid(pid,0)[1]),output.decode(errors="replace")
        finally:
            os.close(fd)
    def assert_app(self):
        self.assertTrue(self.menu.is_file())
        icon=self.menu.read_text()
        self.assertIn(f'Exec="{self.app}/niri-profile-switcher"',icon)
        if shutil.which("desktop-file-validate"):
            subprocess.run(["desktop-file-validate",str(self.menu)],check=True,timeout=5)
        version=subprocess.check_output([str(self.app/"niri-profile-switcher"),"--version"],env=self.env,text=True)
        self.assertEqual(version.strip(),"Niri Profile Switcher 0.2.3")
    def test_real_arch_satisfied_launch_and_uninstall(self):
        rc,out=self.run_script("install-arch.sh",real=True)
        # Works on the actual Arch test machine only if base packages already exist.
        if rc and ("只支持 Arch Linux" in out or "缺少的官方包" in out):
            self.skipTest("actual Arch environment does not have the four base packages")
        self.assertEqual(rc,0,out); self.assert_app()
        data=self.home/".local/share/niri-profile-switcher"
        data.mkdir(); (data/"profile-sentinel").write_text("keep")
        rc,out=self.run_script("install-user.sh",["--uninstall"],real=True)
        self.assertEqual(rc,0,out)
        self.assertFalse(self.menu.exists())
        self.assertTrue((data/"profile-sentinel").exists())
    def test_missing_core_and_samples_native_transaction(self):
        rc,out=self.run_script("install-arch.sh",["--with-samples"],True,TEST_MISSING="niri foot")
        self.assertEqual(rc,0,out); self.assert_app()
        mutations=[x for x in self.calls() if x[0]=="-S"]
        self.assertEqual(mutations,[["-S","--needed","--","extra/niri","extra/foot"]])
        self.assertIn("可选样例依赖",out)
        self.assertTrue((self.fake/"auth").exists())
    def test_dry_run_no_deps_and_nonarch(self):
        rc,out=self.run_script("install-arch.sh",["--dry-run"],TEST_MISSING="python")
        self.assertEqual(rc,0,out); self.assertIn("core/python",out)
        self.assertFalse(self.app.exists()); self.assertFalse((self.fake/"auth").exists())
        self.osrelease.write_text("NAME=Fedora\nID=fedora\n")
        previous=self.calls()
        rc,out=self.run_script("install-arch.sh",["--no-deps"])
        self.assertNotEqual(rc,0); self.assertIn("只支持 Arch Linux",out)
        self.assertEqual(self.calls(),previous)
        self.assertFalse(self.app.exists())
    def test_no_deps_ignores_pacman(self):
        rc,out=self.run_script("install-arch.sh",["--no-deps"],TEST_MISSING="python")
        self.assertEqual(rc,0,out); self.assert_app()
        self.assertEqual(self.calls(),[])
    def test_missing_without_terminal_or_index_no_auth(self):
        rc,out=self.run_script("install-arch.sh",TEST_MISSING="niri")
        self.assertNotEqual(rc,0); self.assertIn("交互式终端",out)
        self.assertFalse((self.fake/"auth").exists()); self.assertFalse(self.app.exists())
        rc,out=self.run_script("install-arch.sh",terminal=True,TEST_MISSING="niri",TEST_REPO="bad")
        self.assertNotEqual(rc,0); self.assertIn("找不到",out)
        self.assertFalse((self.fake/"auth").exists()); self.assertFalse(self.app.exists())
    def test_auth_denied_or_install_failed_never_changes_app(self):
        for status in ({"TEST_AUTH":"deny"},{"TEST_INSTALL":"bad"},{"TEST_INSTALL":"missing-after"}):
            with self.subTest(status=status):
                rc,out=self.run_script("install-arch.sh",terminal=True,TEST_MISSING="niri",**status)
                self.assertNotEqual(rc,0,out); self.assertFalse(self.app.exists())
                self.assertFalse(self.menu.exists())
    def test_private_upgrade_default_stops_before_packages(self):
        self.app.mkdir(parents=True)
        m=self.app/"live-recipes.json"; m.write_text('{"private":"orig"}')
        old=self.app/"niri-profile-switcher"; old.write_text("original-only")
        rc,out=self.run_script("install-arch.sh",TEST_MISSING="niri")
        self.assertNotEqual(rc,0); self.assertIn("私有即时配方",out)
        self.assertEqual(old.read_text(),"original-only")
        self.assertEqual(self.calls(),[])
        rc,out=self.run_script("install-arch.sh",["--no-deps","--allow-public-upgrade"])
        self.assertEqual(rc,0,out); self.assert_app()
        self.assertEqual(m.read_text(),'{"private":"orig"}')
    def test_root_rejected_before_any_writes(self):
        fakeid=self.fake/"id"
        fakeid.write_text("#!/bin/sh\nprintf '0\\n'\n"); fakeid.chmod(0o700)
        self.spec(self.src/"install-arch.sh",{"ID_CMD":fakeid})
        rc,out=self.run_script("install-arch.sh")
        self.assertNotEqual(rc,0); self.assertIn("普通用户",out); self.assertEqual(self.calls(),[])
        self.assertFalse(self.app.exists())

if __name__=="__main__":unittest.main(verbosity=2)

