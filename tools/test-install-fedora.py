#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
"""Fedora installer tests; no real package transaction or live configuration."""
import errno
import json
import os
from pathlib import Path
import pty
import select
import shutil
import subprocess as sp
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parent.parent
OPTS=["--repo=fedora","--repo=updates","--setopt=fedora.gpgcheck=1","--setopt=updates.gpgcheck=1"]

class FedoraInstaller(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        root=Path(self.tmp.name)
        self.bin=root/"fake-bin";self.bin.mkdir()
        self.src=root/"source";self.src.mkdir()
        self.home=root/"home";self.home.mkdir()
        self.config=self.home/".config";self.config.mkdir()
        (self.config/"sentinel").write_text("keep")
        self.app=self.home/".local/share/niri-profile-switcher-app"
        self.menu=self.home/".local/share/applications/dev.niriswitch.Profiles.desktop"
        self.marker=self.bin/"ostree-booted"
        self.os=self.bin/"os-release"
        self.os.write_text('ID=fedora\nVERSION_ID="44"\nVARIANT_ID=workstation\n')
        for name in ("install-fedora.sh","install-user.sh","niri-profile-switcher","live_switch.py",
                     "sample-live-recipes.json","README.md","VERSION"):
            shutil.copy2(ROOT/name,self.src/name)
        rpm=self.bin/"rpm"
        rpm.write_text("""#!/usr/bin/python3
import os,pathlib,sys
here=pathlib.Path(os.environ['FTEST_BIN'])
args=sys.argv[1:]
if args==['--eval','%{_arch}']:
 print(os.environ.get('FTEST_ARCH','x86_64'))
 raise SystemExit(0)
if args[:2]==['-q','--quiet'] and len(args)==3:
 installed=set((here/'installed').read_text().split()) if (here/'installed').exists() else set()
 raise SystemExit(1 if args[2] in set(os.environ.get('FTEST_MISSING','').split())-installed else 0)
raise SystemExit(73)
""")
        dnf=self.bin/"dnf5"
        dnf.write_text("""#!/usr/bin/python3
import json,os,pathlib,sys
here=pathlib.Path(os.environ['FTEST_BIN'])
a=sys.argv[1:]
with (here/'calls').open('a') as f:f.write(json.dumps(a)+'\\n')
if 'repoquery' in a:
 if os.environ.get('FTEST_REPO')=='bad': raise SystemExit(1)
 if os.environ.get('FTEST_REPO')=='wrong-arch': print(a[-1]+'.ppc64le')
 else: print(a[-1]+'.'+os.environ.get('FTEST_ARCH','x86_64'))
elif 'install' in a:
 if os.environ.get('FTEST_INSTALL')=='bad': raise SystemExit(1)
 if os.environ.get('FTEST_INSTALL')!='missing':
  (here/'installed').write_text(' '.join(a[a.index('--')+1:]))
else:raise SystemExit(73)
""")
        auth=self.bin/"sudo"
        auth.write_text("""#!/bin/sh
printf '%s\\n' authorization >> "$FTEST_BIN/auth"
if [ "${FTEST_AUTH:-}" = deny ]; then exit 1; fi
exec "$@"
""".replace(r"\$","$"))
        for p in (rpm,dnf,auth):p.chmod(0o700)
        path=self.src/"install-fedora.sh"
        targets={"RPM":rpm,"DNF":dnf,"SUDO":auth,"PKEXEC":self.bin/"no-pkexec","OS_RELEASE":self.os,
                 "OSTREE_BOOTED":self.marker}
        path.write_text("\n".join(line.split("=",1)[0]+"="+str(targets[line.split("=",1)[0]])
              if line.split("=",1)[0] in targets else line for line in path.read_text().splitlines())+"\n")
        self.env={"HOME":str(self.home),"XDG_CONFIG_HOME":str(self.config),"PATH":"/usr/bin",
                  "LANG":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1","FTEST_BIN":str(self.bin)}

    def tearDown(self):
        self.assertEqual([x.name for x in self.config.iterdir()],["sentinel"])
        self.assertEqual((self.config/"sentinel").read_text(),"keep")
        self.tmp.cleanup()

    def calls(self):
        p=self.bin/"calls"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def go(self,args=(),tty=False,**kw):
        cmd=[str(self.src/"install-fedora.sh"),*args]
        env=dict(self.env,**kw)
        if not tty:
            r=sp.run(cmd,env=env,text=True,capture_output=True,timeout=7)
            return r.returncode,r.stdout+r.stderr
        pid,fd=pty.fork()
        if pid==0:os.execve(cmd[0],cmd,env)
        out=bytearray()
        try:
            end=time.monotonic()+8
            while time.monotonic()<end:
                if not select.select([fd],[],[],.1)[0]:continue
                try:b=os.read(fd,65536)
                except OSError as e:
                    if e.errno==errno.EIO:break
                    raise
                if not b:break
                out.extend(b)
            else:os.kill(pid,9);os.waitpid(pid,0);self.fail("fake Fedora installer timed out")
            return os.waitstatus_to_exitcode(os.waitpid(pid,0)[1]),out.decode(errors="replace")
        finally:os.close(fd)

    def installed(self):
        self.assertTrue(self.menu.is_file())
        version=sp.check_output([str(self.app/"niri-profile-switcher"),"--version"],env=self.env,text=True).strip()
        self.assertEqual(version,"Niri Profile Switcher 0.2.4")

    def test_existing_deps_and_no_deps_leave_dnf_unused(self):
        code,msg=self.go();self.assertEqual(code,0,msg)
        self.installed();self.assertFalse(self.calls())
        code,msg=self.go(["--no-deps"],FTEST_MISSING="niri")
        self.assertEqual(code,0,msg);self.assertFalse(self.calls())

    def test_native_dnf_confirmation_target_packages_and_repos(self):
        code,msg=self.go(["--with-samples"],True,FTEST_MISSING="niri foot",FTEST_ARCH="aarch64")
        self.assertEqual(code,0,msg);self.installed()
        spec=[x for x in self.calls() if "repoquery" in x]
        mut=[x for x in self.calls() if "install" in x]
        self.assertEqual([x[-1] for x in spec],["niri","foot"])
        self.assertTrue(all("--arch=aarch64,noarch" in x for x in spec))
        self.assertEqual(mut,[[*OPTS,"--setopt=install_weak_deps=False","--setopt=assumeyes=False","--setopt=assumeno=False","install","--","niri","foot"]])

    def test_dry_run_never_reads_repos_or_writes(self):
        code,msg=self.go(["--dry-run"],FTEST_MISSING="niri")
        self.assertEqual(code,0,msg);self.assertIn("niri",msg)
        self.assertFalse(self.calls());self.assertFalse(self.app.exists())

    def test_non_fedora_and_unsupported_version_arch(self):
        self.os.write_text("ID=arch\nVERSION_ID=44\n")
        code,msg=self.go(["--no-deps"]);self.assertNotEqual(code,0);self.assertIn("只支持 Fedora",msg)
        self.os.write_text("ID=fedora\nVERSION_ID=43\n")
        code,msg=self.go();self.assertNotEqual(code,0);self.assertIn("44/45",msg)
        self.os.write_text("ID=fedora\nVERSION_ID=45\n")
        code,msg=self.go(FTEST_ARCH="ppc64le");self.assertNotEqual(code,0);self.assertIn("ppc64le",msg)
        self.assertFalse(self.calls());self.assertFalse(self.app.exists())

    def test_atomic_never_runs_native_dependency_manager(self):
        for variant, marker in (("silverblue",False),("kinoite",False),("workstation",True)):
            self.os.write_text(f"ID=fedora\nVERSION_ID=45\nVARIANT_ID={variant}\n")
            if marker:self.marker.touch()
            code,msg=self.go(tty=True,FTEST_MISSING="niri")
            self.assertNotEqual(code,0);self.assertIn("Atomic",msg)
            self.assertFalse(self.app.exists())
        self.assertFalse(self.calls())
        code,msg=self.go(["--no-deps"]);self.assertEqual(code,0,msg);self.installed()
        self.assertFalse(self.calls())

    def test_wrong_arch_and_auth_failure_stop_application_mutation(self):
        for env in ({"FTEST_REPO":"bad"},{"FTEST_REPO":"wrong-arch"},
                    {"FTEST_AUTH":"deny"},{"FTEST_INSTALL":"bad"},{"FTEST_INSTALL":"missing"}):
            code,msg=self.go(tty=True,FTEST_MISSING="niri",**env)
            self.assertNotEqual(code,0,msg)
            self.assertFalse(self.app.exists());self.assertFalse(self.menu.exists())

    def test_private_desktop_never_overwritten_before_package_stage(self):
        self.app.mkdir(parents=True); f=self.app/"live-recipes.json"; f.write_text('{"old":"keep"}')
        code,msg=self.go(tty=True,FTEST_MISSING="niri")
        self.assertNotEqual(code,0);self.assertIn("私有即时配方",msg)
        self.assertFalse(self.calls());self.assertEqual(f.read_text(),'{"old":"keep"}')

if __name__=="__main__":unittest.main(verbosity=2)

