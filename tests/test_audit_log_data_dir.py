"""The audit log lives under data_dir(), like every other daemon-wide store.

Before this fix ``AuditLog._ensure_init`` hard-coded ``~/.local/share/
sourceprep/audit_log.db``, which ignored ``$PREP_DATA_DIR`` (a Phase 113
miss) and let the test suite write ``mcp_tool_call`` rows into the
developer's real audit database.  The conftest isolates ``data_dir()``
per test; the singleton is reset per test so that isolation holds.
"""

from prep.core import paths
from prep.core.audit_log import AuditLog, get_audit_log


def test_lazy_init_uses_data_dir():
    log = AuditLog()
    log.record("mcp_tool_call", "x", severity="info")
    assert (paths.data_dir() / "audit_log.db").exists()


def test_singleton_records_here_for_the_next_test():
    get_audit_log().record("mcp_tool_call", "left over", severity="info")
    assert get_audit_log().count(event_type="mcp_tool_call") == 1


def test_singleton_is_fresh_per_test():
    assert get_audit_log().count(event_type="mcp_tool_call") == 0
