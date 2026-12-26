from modules.judgments.backends.open_weight import match_option


def test_match_option():
    assert match_option("ANSWER: yes", ["yes", "no"]) == "yes"
    assert match_option("answer: Billing", ["billing", "technical"]) == "billing"
    assert match_option("I think ANSWER: technical.", ["billing", "technical"]) == "technical"
    assert match_option("no idea", ["billing", "technical"]) is None
