"""Skill checks on small texts. No data needed."""

from explorer import checks

GOOD = "---\nname: demo-skill\ndescription: Does one thing well.\nallowed-tools: Read, Grep\n---\nBody\n"


def test_front_matter_passes_for_good_skill():
    assert checks.front_matter_problems(GOOD, "demo-skill") == []


def test_front_matter_flags_missing_parts_and_folder_mismatch():
    text = "---\nname: Demo Skill\n---\nBody"
    problems = checks.front_matter_problems(text, "demo-skill")
    assert "no description" in problems
    assert "name not lowercase-hyphen" in problems
    assert any(p.startswith("name ≠ folder") for p in problems)
    assert checks.front_matter_problems("just text", None) == ["no front matter"]


def test_hidden_characters_and_secrets():
    assert checks.hidden_characters("plain") == []
    assert checks.hidden_characters("a‮b​c") == [
        "U+202E RIGHT-TO-LEFT OVERRIDE",
        "U+200B ZERO WIDTH SPACE",
    ]
    assert checks.secrets("token ghp_" + "a" * 36) == ["GitHub token"]
    assert checks.secrets("-----BEGIN RSA PRIVATE KEY-----") == ["Private key block"]
    assert checks.secrets("nothing here") == []


def test_tool_list_treats_formats_the_same():
    """The stage 9 bug: a space-separated string and a YAML list must give one list."""
    assert checks.tool_list("Read Write Edit") == checks.tool_list(["Read", "Write", "Edit"])
    assert checks.tool_list("Read, Write, Edit") == ["Read", "Write", "Edit"]
    assert checks.tool_list("Bash(git log:*) Read") == ["Bash(git log:*)", "Read"]


def test_tools_change_real_case_bash_removed():
    """3550625279-ux/LLM-wiki-Vault canvas: the only real change is that Bash was removed."""
    origin = "---\nallowed-tools: Read, Write, Edit, Bash, Glob, Grep\n---\nx"
    copy = "---\nallowed-tools: Read Write Edit Glob Grep\n---\nx"
    change = checks.tools_change(origin, copy)
    assert change["added"] == [] and change["removed"] == ["Bash"] and change["widened"] == []


def test_tools_change_widening():
    change = checks.tools_change(
        "---\nallowed-tools: Read\n---\nx", "---\nallowed-tools: Read Bash\n---\nx"
    )
    assert change["widened"] == ["Bash"]


def test_text_checks_mark_inherited_and_introduced():
    origin = GOOD + "​"
    copy = GOOD + "​ key AKIAABCDEFGHIJKLMNOP"
    found = {
        c.name.split(" (")[0]: c.result for c in checks.text_checks(origin, copy, "demo-skill")
    }
    assert found["Hidden Unicode"] == "inherited"
    assert found["Secret-like strings"] == "introduced"


def test_risk_flags_use_stage_9_patterns():
    assert checks.risk_flags("import shutil\nshutil.rmtree(p)\nrequests.get(u)") == [
        "network",
        "deletes_files",
    ]
    assert checks.risk_flags(None) == []
