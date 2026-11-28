import unittest

from prompts import cost_aware_paragraph
from study.conditions import VARIANTS, build_system_prompt
from study.decision_quality import decision_rows, summarize_decisions
from study.design import Policy
from study.session import run_task_session
from study.tasks import free_task
from tests.test_agent import FakeClient, reply
from tests.test_free_form import FreeStudent
from tests.test_round_cap import RecordingClient


class CostAwarePromptTests(unittest.TestCase):
    def test_threshold_comes_from_the_two_costs(self):
        text = cost_aware_paragraph(2000, 7000)
        self.assertIn("29 percent", text)
        self.assertIn("2,000", text)
        self.assertIn("7,000", text)
        self.assertIn("10 percent", cost_aware_paragraph(1000, 10000))

    def test_paragraph_mentions_the_tool_and_stays_short(self):
        text = cost_aware_paragraph()
        self.assertIn("ask_user", text)
        self.assertLess(len(text.split()), 160)

    def test_variant_replaces_only_the_ask_when_unclear_paragraph(self):
        default = build_system_prompt(Policy.WHEN_UNCLEAR)
        aware = build_system_prompt(Policy.WHEN_UNCLEAR, variant="cost_aware")
        self.assertNotEqual(default, aware)
        self.assertTrue(aware.endswith(cost_aware_paragraph()))
        self.assertEqual(default.split("\n\n")[0], aware.split("\n\n")[0])

    def test_bad_variants_are_rejected(self):
        with self.assertRaises(ValueError):
            build_system_prompt(Policy.WHEN_UNCLEAR, variant="nope")
        with self.assertRaises(ValueError):
            build_system_prompt(Policy.NEVER, variant="cost_aware")
        self.assertEqual(VARIANTS, ("default", "cost_aware"))


class VariantSessionTests(unittest.TestCase):
    def test_the_variant_reaches_the_model_and_the_record(self):
        client = RecordingClient([reply(content="Done.")])
        record = run_task_session(client, "m", free_task(6), Policy.WHEN_UNCLEAR, None,
                                  FreeStudent(), variant="cost_aware")
        self.assertEqual(record["policy_variant"], "cost_aware")
        self.assertIn("decide for yourself", client.calls[0]["messages"][0]["content"])

    def test_default_variant_is_recorded_as_default(self):
        client = FakeClient([reply(content="Done.")])
        record = run_task_session(client, "m", free_task(6), Policy.WHEN_UNCLEAR, None, FreeStudent())
        self.assertEqual(record["policy_variant"], "default")


class DecisionQualityTests(unittest.TestCase):
    @staticmethod
    def record(spec, asked, policy="ask_when_unclear", tokens=1000, passed=True):
        return {"technical_failure": False, "policy": policy, "n_questions": 1 if asked else 0,
                "total_tokens": tokens, "passed": passed, "spec": spec}

    def test_confusion_counts(self):
        records = [self.record(0.0, True), self.record(0.0, False), self.record(1.0, True),
                   self.record(1.0, False), self.record(1.0, False)]
        df = decision_rows(records, "v", specificity_of=lambda r: r["spec"])
        row = summarize_decisions(df).iloc[0]
        self.assertEqual(row["asked_when_needed"], 1)
        self.assertEqual(row["asked_needlessly"], 1)
        self.assertEqual(row["missed"], 1)
        self.assertEqual(row["correctly_skipped"], 2)
        self.assertAlmostEqual(row["decision_accuracy"], 0.6)

    def test_other_policies_and_free_sessions_are_ignored(self):
        records = [self.record(0.0, True, policy="never_ask"),
                   {**self.record(0.0, True), "free_form": True}]
        df = decision_rows(records, "v", specificity_of=lambda r: r["spec"])
        self.assertTrue(df.empty)

    def test_tokens_per_solved_counts_all_tokens(self):
        records = [self.record(0.0, True, tokens=1000, passed=True),
                   self.record(0.0, True, tokens=3000, passed=False)]
        df = decision_rows(records, "v", specificity_of=lambda r: r["spec"])
        self.assertEqual(summarize_decisions(df).iloc[0]["tokens_per_solved"], 4000)


if __name__ == "__main__":
    unittest.main()