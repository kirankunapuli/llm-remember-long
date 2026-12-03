"""Local stdio MCP server. The database belongs to one trusted local operator."""
import os

from mcp.server.fastmcp import FastMCP

from memory import Memory

mcp = FastMCP("Remember Long")
memory = Memory(os.environ.get("MEMORY_DB", "memory.sqlite"))


@mcp.tool()
def remember(kind: str, subject: str, statement: str, reason: str,
             provenance: dict[str, str], valid_from: str) -> str:
    """Record a customer instruction or consent choice."""
    return memory.remember(kind, subject, statement, reason, provenance, valid_from)


@mcp.tool()
def recall(subject: str, as_of: str | None = None, known_at: str | None = None) -> list[dict]:
    """Read active records by subject, effective time, and the view an agent holds."""
    return memory.recall(subject, as_of, known_at=known_at)


@mcp.tool()
def episode(subject: str, since: str, until: str | None = None) -> list[dict]:
    """Read the decisions that took effect inside a window, newest first."""
    return memory.episode(subject, since, until)


@mcp.tool()
def timeline(subject: str) -> list[dict]:
    """Read every decision and refusal written for a subject, in recorded order."""
    return memory.timeline(subject)


@mcp.tool()
def request_supersession(record_id: str, statement: str, reason: str,
                         evidence: dict | None = None, provenance: dict[str, str] | None = None,
                         known_at: str | None = None) -> dict:
    """Submit a proposed replacement to the policy gate."""
    return memory.propose(record_id, statement, reason, provenance, known_at)


@mcp.tool()
def explain_refusal(record_id: str) -> dict:
    """Read the stored rationale and requirements for a replacement."""
    return memory.explain_refusal(record_id)


if __name__ == "__main__":
    mcp.run()
