"""Single owner identity hook; hosted authentication is added in stage 7b."""


def current_owner() -> str:
    return "local"
