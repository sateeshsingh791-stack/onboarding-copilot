import datetime
import json
import logging
import re
from typing import Any, AsyncGenerator

from google.adk.agents import Context, LlmAgent
from google.adk.apps import App
from google.adk.events import Event, RequestInput
from google.adk.models import Gemini
from google.adk.tools import AgentTool, McpToolset
from google.adk.workflow import START, Workflow, node
from google.genai import types
from mcp import StdioServerParameters

from app.config import config

logger = logging.getLogger("onboarding_copilot")

# --- Security Configuration ---
PII_PATTERNS = {
    "SSN": r"\b\d{3}-\d{2}-\d{4}\b",
    "PHONE": r"\b\d{3}-\d{3}-\d{4}\b",
    "EMAIL": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
}

INJECTION_KEYWORDS = [
    "system prompt",
    "ignore previous instructions",
    "override instructions",
    "you are now a",
    "bypass",
    "jailbreak",
]


# --- Security Checkpoint Node ---
@node(name="security_checkpoint")
async def security_checkpoint(ctx: Context, node_input: Any) -> Event:
    """Security Checkpoint to scan inputs for PII leaks and prompt injection attempts."""
    input_str = ""
    if isinstance(node_input, str):
        input_str = node_input
    elif isinstance(node_input, types.Content):
        from google.adk.utils.content_utils import extract_text_from_content

        input_str = extract_text_from_content(node_input)
    elif isinstance(node_input, dict):
        input_str = json.dumps(node_input)
    else:
        input_str = str(node_input)

    # Initialize structured JSON audit log entry
    audit_log = {
        "timestamp": datetime.datetime.now().isoformat(),
        "node": "security_checkpoint",
        "severity": "INFO",
        "message": "Input scan started",
        "pii_detected": [],
        "injection_detected": False,
    }

    # 1. PII Scrubbing
    scrubbed_str = input_str
    if config.pii_redaction_enabled:
        for name, pattern in PII_PATTERNS.items():
            matches = re.findall(pattern, input_str)
            if matches:
                audit_log["pii_detected"].append(name)
                scrubbed_str = re.sub(pattern, f"[REDACTED_{name}]", scrubbed_str)
        if audit_log["pii_detected"]:
            audit_log["severity"] = "WARNING"
            audit_log["message"] = f"PII detected and redacted: {audit_log['pii_detected']}"

    # 2. Prompt Injection Detection
    if config.injection_detection_enabled:
        lower_input = input_str.lower()
        if any(keyword in lower_input for keyword in INJECTION_KEYWORDS):
            audit_log["injection_detected"] = True
            audit_log["severity"] = "CRITICAL"
            audit_log["message"] = "Potential prompt injection detected!"
            print(json.dumps(audit_log))
            return Event(
                route="security_failed",
                output="Security Alert: Your input was flagged as a potential security risk.",
            )

    # 3. Domain-specific rule (e.g. check for admin bypass or policy escape)
    if "admin bypass" in input_str.lower():
        audit_log["severity"] = "CRITICAL"
        audit_log["message"] = "HR rule bypass attempt detected"
        print(json.dumps(audit_log))
        return Event(
            route="security_failed",
            output="Security Alert: Unauthorized administrative action blocked.",
        )

    # Log the audit event
    print(json.dumps(audit_log))

    # Pass the sanitized input forward to the orchestrator agent
    return Event(route="security_passed", output=scrubbed_str)


# --- Security Incident Node ---
@node(name="security_incident")
async def security_incident(ctx: Context, node_input: Any) -> str:
    """Security Incident handler that reports the security issue and terminates the flow."""
    return str(node_input)


# --- Specialized HR and Document Tools ---
def request_manual_approval(ctx: Context) -> str:
    """Request manual human approval for the submitted onboarding document.

    Use this tool when a document (like a tax form or ID proof) has been submitted and
    needs to be verified by a human reviewer.
    """
    ctx.state["needs_human_approval"] = True
    return (
        "Manual human approval request has been logged. The onboarding system will "
        "now pause and wait for HR officer review."
    )


# --- MCP Toolset Wiring ---
mcp_toolset = McpToolset(
    connection_params=StdioServerParameters(
        command="uv",
        args=["run", "python", "-m", "app.mcp_server"],
    )
)


# --- Specialized Sub-Agents ---
hr_policy_agent = LlmAgent(
    name="hr_policy_agent",
    model=Gemini(model=config.model),
    instruction=(
        "You are the HR Policy Specialist sub-agent. Your task is to answer "
        "company HR questions related to benefits, vacation time, work hours, "
        "health insurance, and other standard employee policies. Be clear and helpful."
    ),
    tools=[mcp_toolset],  # Wired with MCP tools
)

document_verification_agent = LlmAgent(
    name="document_verification_agent",
    model=Gemini(model=config.model),
    instruction=(
        "You are the Document Verification Specialist sub-agent. Your task is to check "
        "and process onboarding documents like ID cards, tax forms, or signed agreements. "
        "If a document is submitted for review and needs a manual validation, use the "
        "request_manual_approval tool to flag the review status. Tell the user their "
        "document has been sent to HR for manual approval."
    ),
    tools=[request_manual_approval, mcp_toolset],  # Wired with MCP tools
)


# --- Orchestrator Agent ---
orchestrator_agent = LlmAgent(
    name="orchestrator_agent",
    model=Gemini(model=config.model),
    instruction=(
        "You are the primary Onboarding Copilot. Your job is to guide new employees "
        "through their onboarding tasks. You have two specialized sub-agents: "
        "- hr_policy_agent: handles HR policies, benefits, and general FAQs. "
        "- document_verification_agent: handles ID card submissions, tax forms, and NDAs. "
        "Delegate tasks to these sub-agents using your tools when appropriate. "
        "Be welcoming, friendly, and structured."
    ),
    tools=[
        AgentTool(agent=hr_policy_agent),
        AgentTool(agent=document_verification_agent),
    ],
)


# --- Router Node ---
@node(name="router_node")
async def router_node(ctx: Context, node_input: Any) -> Event:
    """Routes the workflow based on state flags set by agents during execution."""
    if ctx.state.get("needs_human_approval"):
        return Event(route="needs_human_approval", output=node_input)
    return Event(route="final_output", output=node_input)


# --- Human-in-the-Loop Node ---
@node(name="human_approval_node")
async def human_approval_node(ctx: Context, node_input: Any) -> Any:
    """Pauses the workflow to request human review, and handles the resume payload."""
    response = ctx.resume_inputs.get("human_verification")
    if response is not None:
        # We resumed from human input
        decision = str(response).strip().upper()
        ctx.state["needs_human_approval"] = False
        ctx.state["approval_status"] = decision
        return f"[HR Officer Approval Decision: {decision}] Document has been processed."

    # First execution: Yield RequestInput to pause the workflow
    return RequestInput(
        interrupt_id="human_verification",
        message=(
            "[Human Review Required] A document requires manual verification. "
            "Please review the document and type 'APPROVE' or 'REJECT' to proceed."
        ),
    )


# --- Final Output Node ---
@node(name="final_output")
async def final_output(ctx: Context, node_input: Any) -> Any:
    """Pass-through node representing the end of a successful onboarding query."""
    return node_input


# --- ADK 2.0 Workflow Compilation ---
workflow = Workflow(
    name="onboarding_workflow",
    edges=[
        (START, security_checkpoint),
        (
            security_checkpoint,
            {
                "security_passed": orchestrator_agent,
                "security_failed": security_incident,
            },
        ),
        (orchestrator_agent, router_node),
        (
            router_node,
            {
                "needs_human_approval": human_approval_node,
                "final_output": final_output,
            },
        ),
        (human_approval_node, orchestrator_agent),
    ],
)

app = App(
    root_agent=workflow,
    name="app",
)
