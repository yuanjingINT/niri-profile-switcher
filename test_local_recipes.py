# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
"""A local attestation is explicit, private, and does not override shipped samples."""
from pathlib import Path
import json
import tempfile
import unittest
import live_switch as live

class TestPrivateRecipes(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory()
  self.root=Path(self.temp.name)
  self.rec=self.root/"local-live-recipes.json"
 def tearDown(self):
  self.temp.cleanup()
 def write(self,data,mode=0o600):
  self.rec.write_text(json.dumps(data))
  self.rec.chmod(mode)
 def test_known_sample_cannot_be_overridden(self):
  sample=next(iter(live.recipes()["profiles"]))
  self.write({"profiles":{sample:"nyxuri","a"*64:"orbit"}})
  self.assertEqual(live.recipes(self.root)["profiles"][sample],"portable")
  self.assertEqual(live.recipes(self.root)["profiles"]["a"*64],"orbit")
 def test_insecure_mode_ignored(self):
  self.write({"profiles":{"a"*64:"orbit"}},0o644)
  self.assertNotIn("a"*64,live.recipes(self.root)["profiles"])
 def test_links_and_unknown_adapters_ignored(self):
  target=self.root/"other"
  target.write_text(json.dumps({"profiles":{"a"*64:"orbit"}}))
  target.chmod(0o600)
  self.rec.symlink_to(target)
  self.assertNotIn("a"*64,live.recipes(self.root)["profiles"])
  self.rec.unlink()
  self.write({"profiles":{"a"*64:"arbitrary-command","not-a-digest":"orbit"}})
  self.assertNotIn("a"*64,live.recipes(self.root)["profiles"])
  self.assertNotIn("not-a-digest",live.recipes(self.root)["profiles"])
 def test_packaged_registry_has_only_public_recipe(self):
  self.assertEqual(set(live.recipes()["profiles"].values()),{"portable"})
  self.assertNotIn("orbit_bin",live.recipes())
if __name__=="__main__":unittest.main(verbosity=2)

