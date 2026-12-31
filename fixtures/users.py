import pytest

from api.client import LendApi


def _login(username):
    api = LendApi()
    assert api.login(username).status_code == 200
    return api


@pytest.fixture
def guest(fresh):
    """Khách chưa đăng nhập."""
    return LendApi()


@pytest.fixture
def an(fresh):
    """sv01: sinh viên, không ở câu lạc bộ."""
    return _login("sv01")


# TODO: fixture binh (sv02, câu lạc bộ) và staff (nhân viên)
