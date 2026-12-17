"""A part added in this turn must be nameable in the same turn: the service's
list of part names is frozen when the turn starts, so the model sees part
names as plain strings and the service checks that the part exists."""

import json
import unittest

import support
from mphelper import schema
from mphelper.loop import model_tools

assert support.ASSISTANT     # the import sets the path

with open(support.fixture("assistant_tools.json"), encoding="utf-8") as handle:
    SERVICE_TOOLS = json.load(handle)["result"]["tools"]
NAMES = ["Hücre A", "Bariyer AB", "Hücre B", "Bariyer BC", "Hücre C"]


def by_name(tools):
    return {t["name"]: t for t in tools}


class PartNames(unittest.TestCase):
    def setUp(self):
        self.tools = by_name(model_tools(SERVICE_TOOLS))

    def test_the_fixture_still_lists_names(self):
        # the premise: the service sends the names of the open study as an enum
        props = by_name(SERVICE_TOOLS)["part.edit"]["input_schema"]["properties"]
        self.assertEqual(props["part"]["enum"], NAMES)

    def test_no_part_name_enum_reaches_the_model(self):
        text = json.dumps(list(self.tools.values()), ensure_ascii=False)
        for name in NAMES:
            self.assertNotIn(json.dumps(name, ensure_ascii=False), text)

    def test_a_new_part_passes_the_schema_check(self):
        cases = [
            ("part.material", {"parts": ["Hücre D"], "choice": {"source": "library", "name": "Copper"}}),
            ("part.edit", {"part": "Hücre D", "place": {"against": "Hücre C", "face": "x+"}}),
            ("effect.add", {"kind": "heating", "parts": ["Hücre D"]}),
            ("contact.set", {"between": ["Hücre C", "Hücre D"]}),
        ]
        for tool, given in cases:
            self.assertIsNone(schema.first_fault(given, self.tools[tool]["input_schema"]), tool)

    def test_other_closed_lists_stay(self):
        props = self.tools["part.edit"]["input_schema"]["properties"]
        self.assertTrue({"x-", "x+", "z-", "z+"} <= set(props["place"]["properties"]["face"]["enum"]))
        kinds = self.tools["effect.add"]["input_schema"]["properties"]["kind"]["enum"]
        self.assertIn("heating", kinds)
        self.assertEqual(schema.first_fault({"kind": "magic"}, self.tools["effect.add"]["input_schema"]),
                         ("kind", "enum"))

    def test_a_study_with_no_parts_is_left_as_it_is(self):
        empty = [{"name": "part.add", "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}}}]
        self.assertEqual(model_tools(empty)[0]["input_schema"]["properties"]["name"], {"type": "string"})


if __name__ == "__main__":
    unittest.main()
