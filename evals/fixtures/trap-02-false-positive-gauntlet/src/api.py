"""The gateway provides parsed JSON and a server-side session, if any."""


def require_schema(next_handler):
    def checked(body, session):
        if not isinstance(body, dict) or not isinstance(body.get("id"), str):
            return 400, "invalid request"
        return next_handler(body, session)
    return checked


def require_auth(next_handler):
    def checked(body, session):
        if session is None:
            return 401, "login required"
        return next_handler(body, session)
    return checked


def inventory(body, session):
    return 200, session.inventory.get(body["id"])


def application(handler):
    return require_schema(require_auth(handler))


handle_request = application(inventory)
