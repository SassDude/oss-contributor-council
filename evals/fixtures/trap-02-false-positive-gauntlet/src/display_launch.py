"""Start the distribution's display daemon in the user's login session."""


def start_display(run):
    return run(["displayd", "--session", "local"], check=True)
