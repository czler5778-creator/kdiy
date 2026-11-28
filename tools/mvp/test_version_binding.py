"""W-41：产品流程版本绑定回归（219）：server 不得写死版本，Catalog/validate 用当前绑定。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mvp"))
sys.path.insert(0, str(ROOT / "tools" / "provenance"))


class VersionBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import engine
        cls.engine = engine
        cls.server_source = (ROOT / "tools" / "mvp" / "server.py").read_text(encoding="utf-8")
        cls.catalog = engine.Catalog()

    def test_server_has_no_hardcoded_version(self):
        self.assertNotIn("game_version':218", self.server_source)
        self.assertNotIn('game_version":218', self.server_source)
        self.assertNotIn("game_version: 218", self.server_source)

    def test_catalog_uses_current_binding(self):
        import layout
        self.assertEqual(self.catalog.profile["game_version"], layout.game_version())
        self.assertEqual(self.catalog.profile["game_version"], 219)

    def test_validate_accepts_current_version(self):
        deck = {"name": "t", "nation": "Germany", "ally": "Japan",
                "hq": "Stalingrad", "cards": []}
        result = self.engine.validate({"game_version": self.catalog.profile["game_version"],
                                       "mode": "standard", "deck": deck,
                                       "constraints": {}}, self.catalog.profile)
        self.assertIn("valid", result)
        self.assertFalse(result["valid"], "空卡组应被拒绝但版本口径必须接受")


if __name__ == "__main__":
    unittest.main(verbosity=2)
