"""The shared, seeded faculty users must never query the live data APIs."""

DEMO_EMPLOYEE_IDS = frozenset({"FAC-DEMO-01", "FAC-DEMO-02"})
DEMO_USERNAMES = frozenset({"faculty.demo", "tpo.demo"})


def is_demo_faculty(user, profile):
    """Use the authenticated database profile, never an incoming client flag."""
    return bool(
        profile
        and (
            (profile.employee_id or "").strip().upper() in DEMO_EMPLOYEE_IDS
            or (user.username or "").strip().lower() in DEMO_USERNAMES
        )
    )
