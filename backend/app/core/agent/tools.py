from langchain_core.tools import tool


@tool
def get_current_time() -> str:
    """Get the current date and time."""
    from datetime import datetime

    return datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")


@tool
def lookup_account(phone_number: str) -> str:
    """Look up a customer account by phone number."""
    return (
        f"Account found for {phone_number}: John Doe, Premium Plan, "
        "active since 2022."
    )


@tool
def create_support_ticket(issue: str) -> str:
    """Create a support ticket for the given issue."""
    import random

    ticket_id = random.randint(10000, 99999)
    return (
        f"Support ticket #{ticket_id} created for: {issue}. "
        "You'll receive a confirmation email shortly."
    )


def get_agent_tools() -> list:
    return [get_current_time, lookup_account, create_support_ticket]
