import pytest

from app.agent import GraphAgent
from app.config import Settings
from app.llm import OfflineModel
from app.seed import seed
from app.store import MemoryStore


@pytest.fixture
def store():
    s = MemoryStore()
    seed(s)
    return s


@pytest.fixture
def settings():
    return Settings(model_provider="offline")


@pytest.fixture
def agent(store, settings):
    return GraphAgent(store, OfflineModel(), settings)
