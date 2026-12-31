import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from coresome import creator_storyboard_cpu as cpu


class Exclusions(unittest.TestCase):
    def test_instruction_and_boundary(self):
        plan=[dict(visual_prompt="A lone figure on black rocks.",camera="Hold"),
              dict(visual_prompt="A ship on a lake.",camera="A man approaches."),
              dict(visual_prompt="No people. A humanlike shape in a mountain. No boats.",camera="Hold")]
        self.assertEqual(cpu.conflicts("No people, no boats",plan),[(0,"people"),(1,"people"),(1,"boats")])
        self.assertFalse(cpu.conflicts("Some people walk past boats",plan))
        self.assertFalse(cpu.conflicts("No people", [dict(visual_prompt="Show the mangroves",negative_prompt="crowd")]))

    def test_reject_before_render(self):
        for text,allowed in (("The rocks and a lone figure",False),("Ice drifting on a lake",True)):
            scenes=[dict(title="Iceland",visual_prompt=text,camera="Slow track")]
            result=SimpleNamespace(stdout=json.dumps(dict(scenes=scenes)))
            with patch.object(cpu.subprocess,"run",return_value=result):
                self.assertEqual(cpu.propose("A lagoon without any people.",1,False),scenes if allowed else None)

    def test_scoped_directions(self):
        for brief in ("No people in the opening, then a party.", "First shot, no people. Two hikers join later.",
                      "A boat without people on board. A captain waves from shore."):
            self.assertFalse(cpu.exclusions(brief))
        self.assertEqual(set(cpu.exclusions("No people or text.")), {"people"})
        self.assertEqual(set(cpu.exclusions("No people and no boats.")), {"people","boats"})
