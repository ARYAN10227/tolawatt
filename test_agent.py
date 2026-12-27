import json
import pathlib
import unittest
from unittest import mock

import outbox
from agent import SETUPS, Tools, parse_call, shared_prefix
from codes import CodeBook, full, short, words
from meter import Reading

BOOK = CodeBook()
PEOPLE = json.loads((pathlib.Path(__file__).parent / "answers.json").read_text())


class Codes(unittest.TestCase):
    def test_every_expected_code_is_the_ilos_own(self):
        for person in PEOPLE["dev"] + PEOPLE["held_out"]:
            homes = [r["code"] for r in BOOK.rows if person["ilo_title"] in r["included"]]
            self.assertEqual(homes, [person["code"]], person["id"])

    def test_held_out_answers_are_not_in_dev(self):
        self.assertFalse({p["code"] for p in PEOPLE["dev"]} & {p["code"] for p in PEOPLE["held_out"]})

    def test_answers_do_not_name_the_occupation(self):
        for p in PEOPLE["dev"] + PEOPLE["held_out"]:
            self.assertNotIn(p["ilo_title"].lower(), p["answer"].lower())

    def test_search(self):
        self.assertEqual(BOOK.search("rickshaw puller")[0]["code"], "9331")
        self.assertEqual(BOOK.search("zzzz"), [])
        self.assertLess(len(short(BOOK.by_code["9331"])), len(full(BOOK.by_code["9331"])) / 3)
        self.assertEqual(words("Drivers driving"), ["driv", "driv"])


class ToolRules(unittest.TestCase):
    def test_cannot_save_a_code_no_tool_has_shown(self):
        t = Tools(BOOK, SETUPS["v1"])
        self.assertEqual(t.run("save_answer", {"code": "9331"})[1], "UnseenCode")
        self.assertIsNone(t.saved)
        t.run("read_code", {"code": "9331"})
        self.assertIsNone(t.run("save_answer", {"code": "9331"})[1])
        self.assertEqual(t.saved, "9331")

    def test_guard_finds_the_tyre_repairer_in_either_spelling(self):
        plain, guarded = Tools(BOOK, SETUPS["v1"]), Tools(BOOK, SETUPS["once"])
        plain.run("search_codes", {"query": "tire repair"})
        guarded.run("search_codes", {"query": "tire repair"})
        self.assertNotIn("8141", plain.shown)
        self.assertIn("8141", guarded.shown)

    def test_guard_says_what_can_be_saved(self):
        t = Tools(BOOK, SETUPS["once"])
        t.run("read_code", {"code": "9331"})
        text, error = t.run("save_answer", {"code": "55.00"})
        self.assertEqual(error, "UnseenCode")
        self.assertIn("9331 Hand and Pedal Vehicle Drivers", text)
        self.assertEqual(t.run("save_answer", {"code": "55.00"})[1], "Repeated")
        self.assertIsNone(t.saved)

    def test_errors_are_reported(self):
        t = Tools(BOOK, SETUPS["v1"])
        self.assertEqual(t.run("read_code", {"code": "0000"})[1], "UnknownCode")
        self.assertEqual(t.run("search_codes", {"query": "zzzz"})[1], "NoMatch")
        self.assertEqual(t.run("fly", {})[1], "UnknownTool")


class Setups(unittest.TestCase):
    def test_reasoning_can_be_limited_to_the_first_call(self):
        self.assertEqual([SETUPS["once"].thinks(i) for i in range(3)], [True, False, False])
        self.assertEqual([SETUPS["v1"].thinks(i) for i in range(2)], [True, True])
        self.assertFalse(SETUPS["name"].thinks(0))

    def test_only_the_named_search_asks_for_a_job_name(self):
        self.assertNotEqual(SETUPS["name"].tools[0], SETUPS["v1"].tools[0])
        self.assertEqual(SETUPS["name"].tools[1:], SETUPS["v1"].tools[1:])


class Parts(unittest.TestCase):
    def test_parse_call(self):
        self.assertEqual(parse_call('x <tool_call>\n{"name": "read_code", "arguments": {"code": "1"}}\n</tool_call>'),
                         ("read_code", {"code": "1"}))
        self.assertIsNone(parse_call("no call"))
        self.assertIsNone(parse_call("<tool_call>{bad}</tool_call>"))

    def test_shared_prefix(self):
        self.assertEqual(shared_prefix([1, 2, 3], [1, 2, 4]), 2)
        self.assertEqual(shared_prefix([], [1]), 0)

    def test_energy_units(self):
        used = Reading(2.0, 7.2, 1.0) - Reading(1.0, 3.6, 1.0)
        self.assertAlmostEqual(used.mwh, 1.0)

    def test_outbox_points_envelopes_at_the_real_project(self):
        raw = b'{"sent_at":"2020-01-01T00:00:00Z","trace":{"public_key":"0123456789abcdef0123456789abcdef"}}\n'
        with mock.patch("urllib3.PoolManager") as pool:
            pool.return_value.request.return_value.status = 200
            outbox.send(raw, "https://aaaabbbbccccddddaaaabbbbccccdddd@o1.ingest.sentry.io/42")
        args, kw = pool.return_value.request.call_args
        self.assertIn("o1.ingest.sentry.io/api/42/envelope", args[1])
        self.assertIn(b"aaaabbbb", kw["body"])
        self.assertNotIn(b"01234567", kw["body"])
        self.assertNotIn(b"2020-01-01", kw["body"])  # or Sentry would move the spans by years


if __name__ == "__main__":
    unittest.main()
