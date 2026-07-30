"""Agent Client Protocol adapter.

ACP clients (editors, desktop shells, other agents) spawn ``raven acp`` and speak
JSON-RPC 2.0 over stdio. The adapter is a translation layer only: sessions, turns,
tools and memory all stay in the existing runtime.
"""
