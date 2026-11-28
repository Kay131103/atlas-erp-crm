"""Permission model — enforced SERVER-SIDE on every tool call.

Agent modes:
  read_only   — read tools allowed, write tools blocked outright
  supervised  — read tools allowed, write tools require human approval
  autonomous  — read + write tools allowed without approval

Blocked servers/tools are always refused regardless of mode. This is the
"permission-aware execution" layer: the agent cannot bypass it because
executions only act through this gate.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PermissionVerdict:
    action: str            # "allow" | "approve" | "block"
    reason: str


@dataclass
class AgentPermissions:
    mode: str = "supervised"
    allowed_servers: list[str] = field(default_factory=list)
    blocked_tools: set[str] = field(default_factory=set)

    def check(self, server_id: str, tool_kind: str, tool_name: str) -> PermissionVerdict:
        if self.allowed_servers and server_id not in self.allowed_servers:
            return PermissionVerdict("block", f"server '{server_id}' not allowed for this agent")
        if tool_name in self.blocked_tools:
            return PermissionVerdict("block", f"tool '{tool_name}' is blocked for this agent")
        if tool_kind == "read":
            return PermissionVerdict("allow", "read tool")
        # write tool:
        if self.mode == "read_only":
            return PermissionVerdict("block", f"mode '{self.mode}' blocks write tool '{tool_name}'")
        if self.mode == "supervised":
            return PermissionVerdict("approve", f"write tool '{tool_name}' requires human approval")
        return PermissionVerdict("allow", "write tool, autonomous mode")
