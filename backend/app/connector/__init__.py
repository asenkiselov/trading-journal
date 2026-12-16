"""MCP connector (API-P0-004, D-027): a local program that Claude Code or the desktop app starts.

It holds no rules of its own. Each tool is one call to the app's HTTP API with the agent's key,
so the key check, the allowlist, ownership and validation all stay in the app (D8d-1).
"""
