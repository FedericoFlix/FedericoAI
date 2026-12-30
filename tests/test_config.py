from app.core.config import Config


def test_config_loads():
    config = Config().get()

    assert config["application"]["name"] == "FedericoAI"
    assert config["ai"]["provider"] == "deepseek"
    assert config["ai"]["deepseek"]["model"] == "deepseek-chat"
    assert config["ai"]["ollama"]["model"] == "qwen2.5:7b"
