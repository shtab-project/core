"""Shared Shtab core constants."""

# Cookies are shared by every app on the same host (the port is ignored), so the names
# must be unique: other apps on 127.0.0.1 also use access_token and refresh_token.
ACCESS_COOKIE = "shtab_access_token"
REFRESH_COOKIE = "shtab_refresh_token"
# The refresh cookie is sent only to the auth endpoints
REFRESH_COOKIE_PATH = "/api/auth"

ORGANIZATION_ID = 1

USERNAME_MAX_LENGTH = 150
PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128

PLUGIN_ID_MAX_LENGTH = 100
PLUGIN_NAME_MAX_LENGTH = 200
PLUGIN_VERSION_MAX_LENGTH = 100
PLUGIN_URL_MAX_LENGTH = 2048
PLUGIN_ENTRYPOINT_MAX_LENGTH = 500
