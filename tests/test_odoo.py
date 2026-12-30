from app.services.odoo.odoo_service import OdooService


class MockResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return [
            {
                "id": 74,
                "name": "P00074",
                "state": "purchase",
            }
        ]


def test_odoo_search_read(monkeypatch):
    monkeypatch.setenv("ODOO_URL", "https://example.odoo.test")
    monkeypatch.setenv("ODOO_API_KEY", "test-api-key")
    service = OdooService()

    captured = {}

    def mock_post(url, json, timeout):
        captured["url"] = url
        captured["payload"] = json
        captured["timeout"] = timeout
        return MockResponse()

    monkeypatch.setattr(service.session, "post", mock_post)

    result = service.search_read(
        "purchase.order",
        [["state", "=", "purchase"]],
        ["id", "name", "state"],
        1,
    )

    assert result["success"] is True
    assert result["data"][0]["name"] == "P00074"
    assert captured["payload"]["limit"] == 1
    assert "/json/2/purchase.order/search_read" in captured["url"]


def test_odoo_configuration_loaded(monkeypatch):
    monkeypatch.setenv("ODOO_URL", "https://example.odoo.test")
    monkeypatch.setenv("ODOO_API_KEY", "test-api-key")
    service = OdooService()

    assert service.url == "https://example.odoo.test"
    assert bool(service.api_key)
