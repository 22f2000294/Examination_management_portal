
import os
import requests
from getpass import getpass

BASE_URL = "http://127.0.0.1:5000"

email = input("Admin email: ").strip().lower()
password = getpass("Admin password: ")

session = requests.Session()

try:
    # Step 1: Open the login page to obtain the session and CSRF token, if used.
    login_page = session.get(f"{BASE_URL}/login", timeout=5)
    print("Login page status:", login_page.status_code)

    # Step 2: Submit the login form.
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(login_page.text, "html.parser")
    form = soup.find("form")
    payload = {"email": email, "password": password}

    if form:
        for field in form.find_all("input"):
            name = field.get("name")
            if name and name.lower() not in ("email", "password"):
                if field.get("type") == "hidden":
                    payload[name] = field.get("value", "")

    login_response = session.post(
        f"{BASE_URL}/login",
        data=payload,
        allow_redirects=True,
        timeout=5
    )

    print("Login final URL:", login_response.url)
    print("Login response contains invalid credentials:",
          "Invalid email or password." in login_response.text)

    # Step 3: Request the protected bookings API with the same session.
    api_response = session.get(
        f"{BASE_URL}/api/bookings",
        timeout=5
    )

    print("Bookings API status:", api_response.status_code)
    print("Bookings API response:", api_response.text)

except requests.RequestException as error:
    print("Request failed:", error)
