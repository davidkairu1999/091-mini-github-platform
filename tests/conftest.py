import pytest

from forgeyard import Forge


@pytest.fixture
def lab(tmp_path):
    instance = Forge(tmp_path)
    instance.initialize()
    return instance
