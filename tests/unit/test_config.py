from localagentbridge.config.settings import default_config


def test_configuration_defaults_are_safe() -> None:
    config = default_config()
    assert config.provider == "ollama"
    assert config.ollama_base_url == "http://127.0.0.1:11434"
    assert config.llamacpp_base_url is None
    assert config.searxng_base_url is None
    assert config.workspace_read_only is True
    assert config.egress_mode == "metadata"
    assert config.git_enabled is False
    assert config.web_search_enabled is False
    assert config.test_execution_enabled is False
    assert config.automatic_model_downloads is False
    assert config.plugin_execution_enabled is False
