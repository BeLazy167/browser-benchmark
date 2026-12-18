#!/usr/bin/env python3
"""Selenium WebDriver for Chrome and Servo.

The default snapshot is Selenium 4.55's accessibility snapshot, the closest thing it has to what agent tools
show. The page's visible text (document.body.innerText) is measured as a separate reader.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import common

TOOL = Path(__file__).resolve().parents[1] / "tools" / "selenium_lib"
SERVO_PORT = 8964


class Selenium:
    def __init__(self, variant):
        self.variant = variant or "chrome"
        self.servo = None
        self.intercepting = False

    def start(self):
        from selenium import webdriver

        if self.variant == "servo":
            self.start_servo()
        elif self.variant == "chrome":
            os.environ["SE_CACHE_PATH"] = str(TOOL / "manager")
            os.environ["SE_AVOID_STATS"] = "true"
            options = webdriver.ChromeOptions()
            options.binary_location = common.chrome()
            version = subprocess.check_output([options.binary_location, "--version"], text=True)
            os.environ["SE_DRIVER_VERSION"] = version.split()[-1]
            options.add_argument("--headless")
            options.enable_bidi = True
            self.driver = webdriver.Chrome(options=options)
        else:
            raise ValueError(self.variant)

    def start_servo(self):
        from selenium import webdriver
        from selenium.webdriver.common.options import ArgOptions
        from selenium.webdriver.common.utils import is_connectable

        self.servo = subprocess.Popen([
            TOOL / "servo/servoshell", "--headless", f"--webdriver={SERVO_PORT}",
            "--config-dir", str(Path.cwd()), "about:blank",
        ])
        try:
            deadline = time.monotonic() + 20
            while not is_connectable(SERVO_PORT, "127.0.0.1"):
                if self.servo.poll() is not None:
                    raise RuntimeError(f"Servo exited with status {self.servo.returncode}")
                if time.monotonic() > deadline:
                    raise TimeoutError("Servo WebDriver did not start")
                time.sleep(0.05)
            self.driver = webdriver.Remote(f"http://127.0.0.1:{SERVO_PORT}", options=ArgOptions())
        except Exception:
            self.stop_servo()
            raise

    def stop_servo(self):
        if self.servo and self.servo.poll() is None:
            self.servo.terminate()
            try:
                self.servo.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.servo.kill()
                self.servo.wait()

    def stop(self):
        try:
            self.driver.quit()
        finally:
            self.stop_servo()

    def open(self, url):
        if self.intercepting:
            # ChromeDriver blocks BiDi callbacks while a classic navigation waits for load.
            self.driver.browsing_context.navigate(
                context=self.driver.current_window_handle, url=url, wait="complete"
            )
        else:
            self.driver.get(url)

    def body(self):
        from selenium.webdriver.common.by import By

        return self.driver.find_element(By.TAG_NAME, "body")

    def snapshot(self):
        return self.driver.accessibility_snapshot().to_text()

    def inner_text(self):
        return self.body().get_property("innerText")

    def text_content(self):
        return self.body().get_property("textContent")

    def rendered_text(self):
        return self.body().text

    def accessibility_full(self):
        return self.driver.accessibility_snapshot(interesting_only=False).to_text()

    def html(self):
        return self.driver.page_source

    def readers(self):
        return ["snapshot", "inner_text", "rendered_text", "text_content", "accessibility_full", "html"]

    def by_role(self, role, name):
        from selenium.webdriver.common.by import By

        # WebDriver exposes computed roles and accessible names on each candidate.
        candidates = {
            "link": "a[href]", "button": "button", "textbox": "input, textarea",
            "combobox": "select", "checkbox": 'input[type="checkbox"]', "radio": 'input[type="radio"]',
        }
        selector = f'{candidates[role]}, [role="{role}"]'
        for element in self.driver.find_elements(By.CSS_SELECTOR, selector):
            if element.accessible_name == name and element.aria_role == role:
                return element
        raise LookupError(f'No {role} named "{name}"')

    def click(self, role, name):
        self.by_role(role, name).click()

    def fill(self, role, name, text):
        field = self.by_role(role, name)
        field.clear()
        field.send_keys(text)

    def select(self, name, option):
        from selenium.webdriver.support.ui import Select

        Select(self.by_role("combobox", name)).select_by_visible_text(option)

    def check(self, role, name):
        field = self.by_role(role, name)
        if not field.is_selected():
            field.click()

    def wait_text(self, text):
        from selenium.webdriver.support.ui import WebDriverWait

        WebDriverWait(self.driver, 10, poll_frequency=0.05).until(
            lambda driver: text in self.snapshot(), message=f"Waiting for {text!r}"
        )

    def wait_loaded(self):
        return ""  # WebDriver waits for navigation with its default page load strategy.

    def screenshot(self, path):
        if not self.driver.save_screenshot(path):
            raise OSError(f"Could not write {path}")

    def set_header(self, base, name, value):
        if self.variant != "chrome":
            return False

        def scoped(request):
            request.set_headers({**request.headers, name: value})

        self.driver.network.add_request_handler([base.rstrip("/") + "/**"], scoped)
        self.intercepting = True
        return True


    def shell(self):
        """A library has no session to reach: the model writes scripts and runs them with this Python."""
        if self.variant != "chrome":
            raise ValueError("the model-driven run covers the chrome variant only")
        version = subprocess.check_output([common.chrome(), "--version"], text=True).split()[-1]
        return {"name": "python", "argv": [str(TOOL / "venv/bin/python")], "session": False, "library": "the Selenium library for Python",
                "env": {"SE_CACHE_PATH": str(TOOL / "manager"), "SE_AVOID_STATS": "true", "SE_DRIVER_VERSION": version},  # the pinned driver, as in start()
                "note": f"Chrome is at {common.chrome()}. Start it headless."}

if __name__ == "__main__":
    if sys.argv[1:2] == ["__serve__"] and Path(sys.prefix) != TOOL / "venv":
        python = TOOL / "venv/bin/python"
        os.execv(python, [str(python), *sys.argv])
    common.main(Selenium)
