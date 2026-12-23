import sys

import pytest


@pytest.fixture(autouse=True)
def isolate_actor_profile_network(monkeypatch, request):
    """Scraper/engine unit tests must not call Wikipedia over the network."""
    if request.path.name == "test_actor_profiles.py":
        return
    for name, module in list(sys.modules.items()):
        if (name == "actor_profiles" or name.endswith(".actor_profiles")) \
                and callable(getattr(module, "fetch_actor_profile", None)):
            monkeypatch.setattr(module, "fetch_actor_profile", lambda actor: None)
