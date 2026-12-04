import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from flask import Flask

from conftest import StubSource, bootstrap
from otto_config import ConfigurationProvider, Context, register_source_factory
from otto_config import endpoint as endpoint_module
from otto_config.endpoint import EndpointHandler, enabled
from otto_config.integrations.fastapi import create_router
from otto_config.integrations.flask import create_blueprint


@pytest.fixture
def ctx(tmp_path, monkeypatch) -> Context:
    """A context whose local profile reads its sources from a properties.json."""
    (tmp_path / "properties.json").write_text(
        json.dumps(
            {
                "properties": {"db.url": "jdbc:h2", "feature.search-enabled": "true"},
                "toggles": {"beta": {"enabled": True}},
            }
        )
    )
    monkeypatch.chdir(tmp_path)
    return Context(
        "my-app",
        profile="local",
        configuration=bootstrap(
            otto__config__sources__enabled="aws.appconfig.properties,aws.appconfig.toggles",
            otto__config__endpoint__configs__apps="other-app, my-app",
        ),
    )


def test_enabled_defaults_to_false():
    assert not enabled(Context("a"))
    assert enabled(Context("a", configuration=bootstrap(otto__config__endpoint__configs__enabled="true")))
    assert endpoint_module.ENABLED_CONFIG_KEY == "otto.config.endpoint.configs.enabled"


class TestHandler:
    def test_serves_all_values_for_the_own_app(self, ctx):
        response = EndpointHandler(ctx).handle("/configs")
        assert response.status == 200
        assert response.content_type == "application/json"
        assert json.loads(response.body) == {
            "db.url": "jdbc:h2",
            "feature.search-enabled": "true",
            "beta": "true",
        }

    def test_serves_a_single_value_as_plain_text(self, ctx):
        response = EndpointHandler(ctx).handle("/configs/db.url")
        assert (response.status, response.body) == (200, "jdbc:h2")
        assert response.content_type.startswith("text/plain")

    def test_relaxed_binding_applies_to_lookups(self, ctx):
        assert EndpointHandler(ctx).handle("/configs/feature.searchEnabled").body == "true"

    def test_unknown_key_is_an_empty_200(self, ctx):
        response = EndpointHandler(ctx).handle("/configs/missing")
        assert (response.status, response.body) == (200, "")

    def test_app_routes(self, ctx):
        handler = EndpointHandler(ctx)
        assert handler.handle("/other-app/configs").status == 200
        assert handler.handle("/other-app/configs/db.url").body == "jdbc:h2"
        assert handler.handle("/my-app/configs/db.url").body == "jdbc:h2"

    def test_unknown_app_and_paths_are_404(self, ctx):
        handler = EndpointHandler(ctx)
        for path in ("/nope/configs", "/nope/configs/db.url", "/", "/foo", "/a/b/c/d", "/my-app/other"):
            assert handler.handle(path).status == 404, path

    def test_literal_configs_segment_wins_over_the_app_variable(self, ctx):
        # "/configs/configs" is the own-app key "configs", not app "configs".
        assert EndpointHandler(ctx).handle("/configs/configs").body == ""

    def test_secrets_are_never_exposed(self):
        register_source_factory("test.endpoint.public", lambda c: StubSource({"public": "1"}))
        register_source_factory("test.endpoint.secret", lambda c: StubSource({"password": "x"}, secrets=True))
        ctx = Context(
            "my-app",
            profile="production",
            configuration=bootstrap(
                otto__config__sources__enabled="test.endpoint.public,test.endpoint.secret",
            ),
        )

        assert ConfigurationProvider(ctx).get_value("password") == "x"
        assert EndpointHandler(ctx).get_values() == {"public": "1"}

    def test_providers_are_refreshed_with_the_context(self):
        shared = StubSource({"k": "1"})
        register_source_factory("test.endpoint.shared", lambda c: shared)
        ctx = Context(
            "my-app",
            profile="production",
            configuration=bootstrap(otto__config__sources__enabled="test.endpoint.shared"),
        )
        handler = EndpointHandler(ctx)

        shared.values = {"k": "2"}
        ctx.refresh()
        assert handler.get_value("k") == "2"

    def test_apps_are_deduplicated(self, ctx):
        assert list(EndpointHandler(ctx)._providers) == ["my-app", "other-app"]


class TestFastApi:
    def client(self, ctx: Context) -> TestClient:
        app = FastAPI()
        app.include_router(create_router(ctx))
        return TestClient(app)

    def test_routes(self, ctx):
        client = self.client(ctx)

        values = client.get("/configs")
        assert values.status_code == 200
        assert values.headers["content-type"] == "application/json"
        assert values.json()["db.url"] == "jdbc:h2"

        value = client.get("/configs/db.url")
        assert (value.status_code, value.text) == (200, "jdbc:h2")
        assert value.headers["content-type"].startswith("text/plain")

        assert client.get("/other-app/configs").json()["db.url"] == "jdbc:h2"
        assert client.get("/other-app/configs/db.url").text == "jdbc:h2"

    def test_not_found_and_methods(self, ctx):
        client = self.client(ctx)
        assert client.get("/nope/configs").status_code == 404
        assert client.get("/nope/configs/x").status_code == 404
        assert client.get("/configs/missing").text == ""
        assert client.post("/configs").status_code == 405

    def test_literal_route_wins(self, ctx):
        assert self.client(ctx).get("/configs/configs").text == ""


class TestFlask:
    def client(self, ctx: Context):
        app = Flask(__name__)
        app.register_blueprint(create_blueprint(ctx))
        return app.test_client()

    def test_routes(self, ctx):
        client = self.client(ctx)

        values = client.get("/configs")
        assert values.status_code == 200
        assert values.content_type == "application/json"
        assert values.get_json()["db.url"] == "jdbc:h2"

        value = client.get("/configs/db.url")
        assert (value.status_code, value.get_data(as_text=True)) == (200, "jdbc:h2")
        assert value.content_type.startswith("text/plain")

        assert client.get("/other-app/configs").get_json()["db.url"] == "jdbc:h2"
        assert client.get("/other-app/configs/db.url").get_data(as_text=True) == "jdbc:h2"

    def test_not_found_and_methods(self, ctx):
        client = self.client(ctx)
        assert client.get("/nope/configs").status_code == 404
        assert client.get("/configs/missing").get_data(as_text=True) == ""
        assert client.post("/configs").status_code == 405

    def test_literal_route_wins(self, ctx):
        assert self.client(ctx).get("/configs/configs").get_data(as_text=True) == ""
