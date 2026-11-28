import unittest

from prompts import FREE_BASE_PROMPT, POLICY_PROMPTS, STUDY_BASE_PROMPT
from study.conditions import build_system_prompt
from study.design import FREE_FIRST_POSITION, FREE_TASKS_PER_PARTICIPANT, Policy, free_assignment
from study.session import run_task_session
from study.tasks import free_task
from study.web_student import WebStudent
from tests.test_agent import FakeClient, reply
from tests.test_web import start_thread, wait_until


class FreeAssignmentTests(unittest.TestCase):
    def test_each_participant_gets_each_policy_once_in_positions_6_to_8(self):
        for p in range(12):
            block = free_assignment(p)
            self.assertEqual([position for position, _ in block], [6, 7, 8])
            self.assertEqual(len(block), FREE_TASKS_PER_PARTICIPANT)
            self.assertEqual({policy for _, policy in block}, set(Policy))

    def test_six_participants_cover_all_orders_and_balance_positions(self):
        orders = {tuple(policy for _, policy in free_assignment(p)) for p in range(6)}
        self.assertEqual(len(orders), 6)
        for index in range(3):
            counts = {}
            for p in range(6):
                policy = free_assignment(p)[index][1]
                counts[policy] = counts.get(policy, 0) + 1
            self.assertEqual(sorted(counts.values()), [2, 2, 2])

    def test_orders_repeat_after_six_participants(self):
        self.assertEqual(free_assignment(0), free_assignment(6))


class FreePromptTests(unittest.TestCase):
    def test_free_prompt_differs_from_the_fixed_prompt_but_keeps_the_policy(self):
        self.assertNotEqual(FREE_BASE_PROMPT, STUDY_BASE_PROMPT)
        for policy in Policy:
            prompt = build_system_prompt(policy, free=True)
            self.assertTrue(prompt.startswith(FREE_BASE_PROMPT))
            self.assertTrue(prompt.endswith(POLICY_PROMPTS[policy]))
            self.assertTrue(build_system_prompt(policy).startswith(STUDY_BASE_PROMPT))

    def test_free_task_shape(self):
        self.assertEqual(free_task(FREE_FIRST_POSITION)["id"], "free1")
        self.assertEqual(free_task(FREE_FIRST_POSITION - 1)["id"], "free0")
        task = free_task(7)
        self.assertTrue(task["free"])
        self.assertIsNone(task["intent"])
        self.assertEqual(task["ambiguities"], [])


class FreeWebStudentTests(unittest.TestCase):
    def test_no_target_description_is_shown(self):
        student = WebStudent()
        thread, outcome = start_thread(student.first_prompt, free_task(6), None)
        self.assertTrue(wait_until(lambda: student.waiting == "prompt"))
        event = student.events[0]
        self.assertEqual(event["type"], "task")
        self.assertTrue(event["free"])
        self.assertIsNone(event["intent"])
        self.assertEqual(student.submit("prompt", "a tip calculator"), "ok")
        thread.join(5)
        self.assertEqual(outcome["value"], "a tip calculator")

    def test_self_assessment_needs_a_rating_from_one_to_five(self):
        student = WebStudent()
        thread, outcome = start_thread(student.self_assessment)
        self.assertTrue(wait_until(lambda: student.waiting == "selfrating"))
        self.assertEqual(student.submit("rating", rating=3), "not_waiting")
        self.assertEqual(student.submit("selfrating", rating=0), "invalid")
        self.assertEqual(student.submit("selfrating", rating=5), "ok")
        thread.join(5)
        self.assertEqual(outcome["value"], 5)


class FreeStudent:
    def first_prompt(self, task, clarity):
        return "write a tip calculator"

    def answer(self, question):
        return "15 percent"

    def review(self, final, project_dir):
        return None

    def self_assessment(self):
        return 4

    def rating(self):
        return 5


class NoSelfAssessmentStudent:
    def first_prompt(self, task, clarity):
        return "write a tip calculator"

    def answer(self, question):
        return "x"

    def review(self, final, project_dir):
        return None

    def rating(self):
        return 3


class FreeSessionTests(unittest.TestCase):
    def test_free_session_has_no_hidden_tests_and_records_the_self_rating(self):
        client = FakeClient([reply(content="Done.")])
        record = run_task_session(client, "m", free_task(6), Policy.NEVER, None, FreeStudent(),
                                  participant_id="P001", position=6)
        self.assertTrue(record["free_form"])
        self.assertIsNone(record["passed"])
        self.assertIsNone(record["score"])
        self.assertIsNone(record["clarity"])
        self.assertEqual(record["self_rating"], 4)
        self.assertEqual(record["rating"], 5)
        self.assertEqual(record["end_reason"], "student_done")
        self.assertEqual(record["prompts"], ["write a tip calculator"])

    def test_a_student_without_self_assessment_still_works(self):
        client = FakeClient([reply(content="Done.")])
        record = run_task_session(client, "m", free_task(7), Policy.ALWAYS, None,
                                  NoSelfAssessmentStudent())
        self.assertIsNone(record["self_rating"])
        self.assertEqual(record["rating"], 3)


if __name__ == "__main__":
    unittest.main()
