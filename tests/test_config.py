from app.core.config import Config


def test_config_loads():
    config = Config().get()

    assert config["application"]["name"] == "FedericoAI"
