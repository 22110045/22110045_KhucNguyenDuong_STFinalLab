import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


@pytest.mark.req("REQ-01")
def test_selenium_login_success(driver, server, fresh):
    driver.get(f"{server}/login")
    wait = WebDriverWait(driver, 10)
    wait.until(EC.visibility_of_element_located((By.NAME, "username"))).send_keys("sv01")
    driver.find_element(By.NAME, "password").send_keys("123456")
    driver.find_element(By.XPATH, "//button[contains(text(),'Đăng nhập')]").click()
    wait.until(lambda d: "/login" not in d.current_url)
    wait.until(lambda d: "Nguyễn An" in d.page_source)


@pytest.mark.req("REQ-01")
def test_selenium_login_wrong_password(driver, server, fresh):
    driver.get(f"{server}/login")
    wait = WebDriverWait(driver, 5)
    wait.until(EC.visibility_of_element_located((By.NAME, "username"))).send_keys("sv01")
    driver.find_element(By.NAME, "password").send_keys("sai_mat_khau")
    driver.find_element(By.XPATH, "//button[contains(text(),'Đăng nhập')]").click()
    alert = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[role='alert']")))
    assert alert.text != ""