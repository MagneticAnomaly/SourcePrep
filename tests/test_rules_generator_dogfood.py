"""The managed rules block tells agents how to report unhelpful prep results.

"Flag it in chat" loses the finding when the session ends.  The instruction
points agents at ``prep_observe`` with a fixed ``dogfood:`` prefix so the
finding lands in the project's observation store, where it can be
aggregated across every registered project.
"""

import pytest

from prep.core.rules_generator import _build_managed_content

_BASE_ARGS = {
    "project_name": "test-project",
    "atlas_content": "IDENTITY: Test project\nSTACK: Python, React",
    "included_paths": ["src/main.py", "src/utils.py"],
    "is_preliminary": False,
    "stats": {"node_count": 42, "edge_count": 100, "coverage_pct": 85},
    "project_id": "aaaa-bbbb-cccc-dddd",
}


@pytest.mark.parametrize("target", ["universal", "claude", "cursor"])
def test_every_target_tells_agents_how_to_report_unhelpful_results(target):
    content = _build_managed_content(**_BASE_ARGS, target=target)
    assert "### Reporting unhelpful results" in content
    assert 'prep_observe(action="save", category="bug"' in content
    assert "dogfood:" in content


def test_dogfood_instruction_lives_in_the_static_section():
    """Phase 147 splits static instructions from volatile context.  The
    instruction must be in the static half so it lands in the committed
    rules file, not the gitignored context file."""
    static = _build_managed_content(**_BASE_ARGS, _sections="static")
    volatile = _build_managed_content(**_BASE_ARGS, _sections="volatile")
    assert "dogfood:" in static
    assert "dogfood:" not in volatile
