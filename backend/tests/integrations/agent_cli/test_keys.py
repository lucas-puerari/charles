import pytest

from charles.integrations.agent_cli.keys import choice_keys


@pytest.mark.parametrize("cli", ["claude", "opencode", "pi"])
def test_an_option_is_its_digit(cli):
    assert choice_keys(cli, 1) == ["1"]
    assert choice_keys(cli, 9) == ["9"]


@pytest.mark.parametrize("choice", [0, 10, -1])
def test_out_of_range(choice):
    with pytest.raises(ValueError, match="1 to 9"):
        choice_keys("claude", choice)


CURSOR = chr(0x276F)  # the mark of the selected line in Claude Code
CLAUDE_QUESTION = f"""\
{CURSOR} Use the AskUserQuestion tool to ask me which color I prefer
──────
 ☐ Color
Which color do you prefer?
{CURSOR} 1. Red
     Pick red
  2. Blue
     ────
  3. Type something.
──────
  4. Chat about this
Enter to select · ↑/↓ to navigate · Esc to cancel



"""


def test_screen_options_of_a_claude_question():
    from charles.integrations.agent_cli.keys import ScreenOption
    from charles.integrations.agent_cli.keys import screen_options

    assert screen_options(CLAUDE_QUESTION) == [
        ScreenOption(1, "Red", "Pick red"),
        ScreenOption(2, "Blue", None),  # a rule under it is no detail
        ScreenOption(3, "Type something.", None),
        ScreenOption(4, "Chat about this", None),
    ]


def test_no_options_unless_numbered_from_one_in_order():
    from charles.integrations.agent_cli.keys import screen_options

    assert screen_options("") == []
    assert screen_options(f"All done.\n{CURSOR} ") == []
    assert screen_options("  2. Blue\n  3. Green") == []
    assert screen_options("  1. Red\n  3. Green") == []
    assert screen_options("> 1. Yes") == [screen_options("1. Yes")[0]]
