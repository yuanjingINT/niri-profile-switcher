# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
import unittest
from live_switch import LiveError,Session,joined_view
def out(*enabled):
 return {x:{"current_mode":0, "logical":{"x":0}} for x in enabled}
def layers(*groups):
 return [dict(output=o,namespace=n) for o in groups for n in ("waybar","rise-dock","wallpaper")]
class TestOutputs(unittest.TestCase):
 def test_two_outputs(self):
  layout=out("display-A","display-B")
  self.assertTrue(Session.present("orbit",joined_view(layout,layers("display-A","display-B"))))
 def test_one_dock_missing(self):
  layout=out("display-A","display-B")
  l=layers("display-A","display-B")
  l.remove(dict(output="display-B",namespace="rise-dock"))
  self.assertFalse(Session.present("orbit",joined_view(layout,l)))
 def test_duplicates_not_covered_by_pair(self):
  layout=out("display-A","display-B")
  l=layers("display-A","display-B")
  l.remove(dict(output="display-B",namespace="rise-dock"))
  l.append(dict(output="display-A",namespace="rise-dock"))
  self.assertFalse(Session.present("orbit",joined_view(layout,l)))
 def test_mixed_shell_and_unknown_displays_refuse(self):
  layout=out("display-A","display-B")
  l=layers("display-A","display-B")
  self.assertFalse(Session.present("orbit",joined_view(layout,l+[dict(output="display-A",namespace="noctalia-dock")])))
  with self.assertRaisesRegex(LiveError,"未知"):
   joined_view(layout,l+[dict(output="FAKE-1",namespace="waybar")])
 def test_disabled_not_required(self):
  layout=out("display-A")
  layout["display-B"]={"current_mode":None,"logical":None}
  self.assertTrue(Session.present("orbit",joined_view(layout,layers("display-A"))))
 def test_nyxuri_multi_display(self):
  screens=out("display-A","display-B")
  l=[dict(output=o,namespace=n) for o in screens for n in ("noctalia-bar-bar","noctalia-dock","noctalia-wallpaper")]
  self.assertTrue(Session.present("nyxuri",joined_view(screens,l)))
  self.assertFalse(Session.present("orbit",joined_view(screens,l)))
if __name__=="__main__":unittest.main(verbosity=2)

