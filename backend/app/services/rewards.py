"""Reward catalog management and parent-approval flow for coin redemptions."""


def list_rewards(db) -> list:
    """Return all available rewards ordered by coin cost."""
    ...


def request_redemption(db, child_id: str, reward_id: str) -> dict:
    """Place coins on hold and create a pending redemption request for parent approval."""
    ...


def approve_redemption(db, redemption_id: str) -> None:
    """Deduct held coins and mark redemption as approved."""
    ...


def deny_redemption(db, redemption_id: str) -> None:
    """Release held coins and mark redemption as denied."""
    ...
