import unittest

from gameplay import label, noun, representatives


class GameplayTests(unittest.TestCase):
    def test_spellings(self):
        for key in ["fece", "faece", "faeces", "feces"]:
            self.assertEqual(label(key), "feces")
        self.assertEqual(label("human_fece"), "human feces")
        self.assertEqual(label("phosphoru"), "phosphorus")
        self.assertEqual(label(" Mechanised  agriculture "), "mechanized agriculture")
        self.assertEqual(label("grass"), "grass")

    def test_single_representative(self):
        keys = ["aquaponic", "aquaponics", "aquaponics_system", "aquaponic_system",
                "phosphoru", "phosphorus", "turkey_PROPN", "turkey"]
        self.assertEqual(representatives(keys), {
            "aquaponics": "aquaponics", "aquaponic system": "aquaponic_system",
            "phosphorus": "phosphorus", "turkey": "turkey"})
        self.assertEqual(label("turkey_PROPN"), "turkey_PROPN")

    def test_preview(self):
        self.assertTrue(noun("crop_rotation", {}))
        self.assertFalse(noun("turkey_PROPN", {}))
        self.assertFalse(noun("hydroponic", {"hydroponic": {"noun": 67, "total": 115}}))
