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
def recall(subject: str, as_of: str | None = None) -> list[dict]:
    """Read active records by subject and effective time."""
    return memory.recall(subject, as_of)


@mcp.tool()
def request_supersession(id: str, statement: str, reason: str,
                         evidence: dict | None = None, provenance: dict[str, str] | None = None) -> dict:
    """Submit a proposed replacement to the policy gate."""
    return memory.propose(id, statement, reason, provenance)


@mcp.tool()
def explain_refusal(id: str) -> dict:
    """Read the stored rationale and requirements for a replacement."""
    return memory.explain_refusal(id)


if __name__ == "__main__":
    mcp.run()
