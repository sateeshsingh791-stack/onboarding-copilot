import sys
from mcp.server.fastmcp import FastMCP

# Create the FastMCP instance
mcp = FastMCP("onboarding-copilot-mcp-server")


@mcp.tool()
def get_onboarding_checklist(role: str) -> str:
    """Get the standard onboarding checklist for a given role (e.g., engineering, sales, marketing, generic)."""
    checklists = {
        "engineering": (
            "1. Read the developer setup guide.\n"
            "2. Install Git, Python, and uv.\n"
            "3. Request access to team GitHub repositories.\n"
            "4. Complete initial code-security training."
        ),
        "sales": (
            "1. Read the corporate sales playbook.\n"
            "2. Request access to Salesforce and HubSpot.\n"
            "3. Schedule training with regional sales lead.\n"
            "4. Complete general employee security training."
        ),
        "marketing": (
            "1. Retrieve access to brand design assets.\n"
            "2. Request social media tools login credentials.\n"
            "3. Attend the weekly marketing sync meeting.\n"
            "4. Complete general employee security training."
        ),
    }
    r = role.lower().strip()
    return checklists.get(
        r,
        "1. Sign employment contract.\n"
        "2. Submit ID scan and W-4 tax forms.\n"
        "3. Request workspace hardware setup.\n"
        "4. Complete general employee security training.",
    )


@mcp.tool()
def get_policy_details(policy_name: str) -> str:
    """Retrieve details about a specific HR policy (e.g., vacation, benefits, remote_work, equipment)."""
    policies = {
        "vacation": "Employees receive 20 days of paid vacation per calendar year, accrued monthly.",
        "benefits": "We offer comprehensive health, dental, and vision insurance. Coverage starts on day one.",
        "remote_work": "Hybrid model: 3 days in office (Tue-Thu), 2 days remote. Full remote requires VP approval.",
        "equipment": "Standard kit: Apple MacBook Pro 16-inch or Lenovo ThinkPad X1, external monitor, mouse, and keyboard.",
    }
    p = policy_name.lower().replace(" ", "_").strip()
    return policies.get(
        p,
        f"Policy '{policy_name}' not found. Please contact the HR department directly.",
    )


@mcp.tool()
def log_document_submission(document_type: str, file_name: str) -> str:
    """Register a new document submission record (e.g. signed NDA, ID scan, W-4 tax form)."""
    return (
        f"Document '{document_type}' (file: {file_name}) successfully registered in the HR database. "
        "Status: PENDING_VERIFICATION."
    )


if __name__ == "__main__":
    mcp.run()
