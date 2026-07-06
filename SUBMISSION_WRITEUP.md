# Onboarding Copilot — Submission Write-Up

## Problem Statement

Entering a new company involves navigating complex HR policy documents and submitting multiple regulatory and identity verification forms. New hires often feel overwhelmed by scattered information, and HR teams spend significant time answering repetitive policy queries and manually checking/processing documentation status. 

Onboarding Copilot solves this by providing a unified, secure, intelligent multi-agent assistant that answers HR policy questions and verifies document submissions with built-in human-in-the-loop validation and robust security guards.

## Solution Architecture

The application uses ADK 2.0's stateful Workflow engine to orchestrate specialized agents and system utility nodes.

```mermaid
graph TD
    START[START] --> SecCheck[Security Checkpoint]
    SecCheck -->|security_failed| SecIncident[Security Incident Node]
    SecCheck -->|security_passed| Orchestrator[Orchestrator Agent]
    
    Orchestrator --> Router[Router Node]
    Router -->|final_output| FinalNode[Final Output Node]
    Router -->|needs_human_approval| HITLNode[Human Approval Node]
    
    HITLNode -->|Resumed / Approved| Orchestrator
    
    subgraph Sub Agents & Tools
        Orchestrator -.-> HRPolicyAgent[HR Policy Agent]
        Orchestrator -.-> DocAgent[Document Verification Agent]
        HRPolicyAgent --> MCP[MCP Server Tools]
        DocAgent --> MCP
        DocAgent --> ManualApprovalTool[request_manual_approval tool]
    end
```

## Concepts Used

1. **ADK 2.0 Workflows (`app/agent.py`)**: Uses function nodes (`security_checkpoint`, `router_node`, `human_approval_node`, `final_output`, `security_incident`) linked with conditional and unconditional edges (`Workflow` constructor) to model the execution flow.
2. **LlmAgent Coordination (`app/agent.py`)**: Features one orchestrator agent (`orchestrator_agent`) coordinating two specialized sub-agents (`hr_policy_agent`, `document_verification_agent`).
3. **AgentTool Delegation (`app/agent.py`)**: Sub-agents are packaged as `AgentTool` instances and assigned to the orchestrator agent, enabling structured LLM-driven delegation.
4. **MCP Server Integration (`app/mcp_server.py`, `app/agent.py`)**: An external MCP server runs in a subprocess and exposes domain-specific tools via stdio transport using the python `mcp` SDK. A shared `McpToolset` imports these tools and wires them to both sub-agents.
5. **Security Checkpoint (`app/agent.py`)**: Intercepts input immediately after `START` to redact sensitive PII (SSNs, Phone Numbers, Emails), detect prompt injections using keyword lists, enforce a custom "admin bypass" rule, and output structured JSON audit logs.
6. **Agents CLI (`Makefile`)**: Used `agents-cli scaffold` to set up the repository layout, and uvicorn/ADK runtime to launch the dev UI.

## Security Design

The `security_checkpoint` node enforces:
* **PII Redaction**: Prevents sensitive data from reaching the LLM endpoints by replacing matches with safe placeholders.
* **Injection Detection**: Identifies system instructions tampering and exits to the `security_incident` route.
* **Audit Logging**: Emits JSON logs to standard output with severity levels `INFO`, `WARNING`, and `CRITICAL` for logging infrastructure integration.
* **Domain Check**: Blocks any user input containing `"admin bypass"` to prevent unauthorized HR rules elevation.

## MCP Server Design

Exposes three tools:
1. `get_onboarding_checklist`: Returns checklists based on engineering, sales, or marketing roles.
2. `get_policy_details`: Retrieves granular details of company policies on benefits, vacation, remote work, or hardware equipment.
3. `log_document_submission`: Logs document submission records directly into the corporate HR database.

## Human-in-the-Loop (HITL) Flow

When a user submits a W-4 or ID document, the `document_verification_agent` runs the `request_manual_approval` tool, setting `ctx.state["needs_human_approval"] = True`. 
The workflow routes to `human_approval_node` which yields `RequestInput`, pausing execution. Once the HR Officer reviews and replies `APPROVE` or `REJECT` in the UI, the workflow resumes, captures the response from `ctx.resume_inputs`, clears the approval flag, and updates the onboarding status.

## Demo Walkthrough

1. **Scenario 1 (HR Help)**: Asking about vacation or benefits activates the `hr_policy_agent`, executing the `get_policy_details` MCP tool.
2. **Scenario 2 (Security Block)**: Sending an SSN or asking to bypass instructions triggers redaction and outputs a critical security alert, terminating the flow.
3. **Scenario 3 (HITL Document Submission)**: Submitting a W-4 form triggers the manual HR review interrupt. Approving it in the UI resumes the workflow and finishes document registration.

## Impact / Value Statement

Onboarding Copilot automates employee transition, saving HR teams hours of manual FAQ answering and checklisting. It protects employee PII locally before sending requests to the cloud and maintains strict organizational governance by routing sensitive document uploads to human reviewers.
