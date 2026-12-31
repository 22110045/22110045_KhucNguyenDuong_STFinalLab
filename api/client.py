import logging

import requests

from config import settings

log = logging.getLogger("edu.api")


class LendApi:
    """Gom mọi lời gọi API vào một lớp; mỗi đối tượng là một phiên đăng nhập riêng."""

    def __init__(self):
        self.http = requests.Session()

    def call(self, method, path, **kwargs):
        res = self.http.request(method, settings.BASE_URL + path, timeout=settings.TIMEOUT, **kwargs)
        log.info("%s %s -> %s (%d ms)", method, path, res.status_code,
                 res.elapsed.total_seconds() * 1000)
        return res

    def login(self, username, password=settings.PASSWORD):
        return self.call("POST", "/api/login", json={"username": username, "password": password})

    # TODO: logout, items, item, lend, loans, loan, act
