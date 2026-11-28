from call_function import available_functions
from functions.ask_user import schema_ask_user
from prompts import FREE_BASE_PROMPT, POLICY_PROMPTS, STUDY_BASE_PROMPT, cost_aware_paragraph
from study.design import MAX_QUESTIONS, Policy

VARIANTS = ("default", "cost_aware")


def build_system_prompt(policy: Policy, free: bool = False, variant: str = "default") -> str:
    if variant not in VARIANTS:
        raise ValueError(f"Unknown variant: {variant}")
    base = FREE_BASE_PROMPT if free else STUDY_BASE_PROMPT
    if variant == "cost_aware":
        if policy != Policy.WHEN_UNCLEAR:
            raise ValueError("The cost_aware variant replaces the ask_when_unclear policy only.")
        paragraph = cost_aware_paragraph()
    else:
        paragraph = POLICY_PROMPTS[policy]
    return base + "\n\n" + paragraph


def tools_for_policy(policy: Policy) -> list[dict]:
    if policy == Policy.NEVER:
        return list(available_functions)
    return list(available_functions) + [schema_ask_user]


def max_questions_for_policy(policy: Policy) -> int:
    return 0 if policy == Policy.NEVER else MAX_QUESTIONS