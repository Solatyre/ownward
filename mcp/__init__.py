"""VivaPrep AI Blackboard Learn MCP Server package (`vivaprep-blackboard-mcp`)."""

from importlib import import_module

__all__ = [
    "MCP_PROTOCOL_VERSION",
    "MCP_SERVER_INFO",
    "SANDBOX_ASSIGNMENTS",
    "TOOL_DEFINITIONS",
    "call_tool_with_trace",
    "dispatch_rpc",
    "get_mcp_config",
    "sanitize_untrusted_text",
]


def __getattr__(name: str):
    """Preserve package exports without preloading the stdio entry point."""
    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(import_module(".blackboard_mcp", __name__), name)
