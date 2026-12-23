"""Tests never send real email, whatever backend/.env holds: an environment variable beats the file."""
import os

os.environ["SMTP_PASSWORD"] = ""
