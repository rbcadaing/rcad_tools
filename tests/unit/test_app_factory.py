from rcad_tools.infrastructure.settings import Settings
from rcad_tools.main import create_app


def test_docs_enabled_outside_production() -> None:
    app = create_app(Settings(_env_file=None, environment="development"))

    assert app.docs_url == "/docs"
    assert app.openapi_url == "/openapi.json"


def test_docs_disabled_in_production() -> None:
    app = create_app(Settings(_env_file=None, environment="production"))

    assert app.docs_url is None
    assert app.redoc_url is None
    assert app.openapi_url is None


def test_cors_enabled_only_when_origins_configured() -> None:
    without = create_app(Settings(_env_file=None))
    with_cors = create_app(Settings(_env_file=None, cors_origins=["https://example.com"]))

    assert all(m.cls.__name__ != "CORSMiddleware" for m in without.user_middleware)
    assert any(m.cls.__name__ == "CORSMiddleware" for m in with_cors.user_middleware)
