"""What a Threads app in development mode can reach, for Meta's refusals of anything beyond it."""

from ..core.errors import SkitError

DEV_MODE = (
    "In development mode Threads reaches only your own posts, the replies under them and Threads Testers' posts; "
    "another account's root post stays out of reach until the app passes App Review."
)


def beyond(error: SkitError) -> SkitError:
    """Meta's refusal, saying that development mode may be why; one skit knows the reason for stays as it is."""
    if error.reason:
        return error
    return type(error)(f"{error} {DEV_MODE}", details=error.details)
