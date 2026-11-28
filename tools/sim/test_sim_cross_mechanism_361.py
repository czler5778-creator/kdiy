"""W-29 跨机制交互矩阵回归（轮 361）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import cross_mechanism_matrix as cmm  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "cross-mechanism-361.json"


class CrossMechanismTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        cls.cells = {row["cell"]: row for row in cls.payload["cells"]}

    def test_matrix_shape_and_summary(self):
        self.assertEqual(self.payload["summary"]["cells"], 5)
        self.assertEqual(self.payload["summary"]["consistent"], 5)
        self.assertEqual(self.payload["summary"]["findings"], [])

    def test_consistent_cells(self):
        counter_weather = self.cells["counter×weather"]
        self.assertTrue(counter_weather["consistent"])
        self.assertTrue(counter_weather["detail"]["cancelled"])
        self.assertTrue(counter_weather["detail"]["weather_in_hand"])

        summon = self.cells["aura×summon"]
        self.assertTrue(summon["consistent"])
        self.assertEqual(summon["detail"]["attack_with_aura"],
                         summon["detail"]["base_attack"] + 1)

        deathrattle = self.cells["aura×deathrattle"]
        self.assertTrue(deathrattle["consistent"])
        self.assertTrue(deathrattle["detail"]["dead_removed"])
        self.assertTrue(deathrattle["detail"]["aura_unit_alive"])

        veteran = self.cells["weather×veteran"]
        self.assertTrue(veteran["consistent"])
        self.assertEqual(veteran["detail"]["after_weather"],
                         veteran["detail"]["veteran_attack"] + 2)

    def test_counter_x_deathrattle_chain_is_real(self):
        """W-33 后带亡计单位可被 AI 选为攻击者：反制取消伤害并消灭攻击者，亡计恰好触发一次。"""
        cell = self.cells["counter×deathrattle"]
        self.assertTrue(cell["consistent"])
        self.assertIsNone(cell["finding"])
        detail = cell["detail"]
        self.assertEqual(detail["attacks_available"], 1)
        self.assertTrue(detail["cancelled"])
        self.assertFalse(detail["attacker_alive"])
        self.assertEqual(detail["death_triggers"], 1)
        self.assertEqual(detail["hand_after"], detail["hand_before"] + 1)


    def test_build_is_deterministic(self):
        again = cmm.build()
        self.assertEqual(again["summary"], self.payload["summary"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
