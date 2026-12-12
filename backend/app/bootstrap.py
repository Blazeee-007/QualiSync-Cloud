import os

from .auth import hasher
from .db import DB, Setting, User

with DB.begin() as db:
    for username, role in (("analyst", "Cloud Analyst"), ("manager", "Operations Manager"),
                           ("admin", "Administrator"), ("auditor", "Read-Only Auditor"),
                           ("integration", "Integration Engineer"), ("security", "Security Analyst")):
        password = os.environ.get(f"BOOTSTRAP_{username.upper()}_PASSWORD")
        if password and len(password) < 16:
            raise RuntimeError(f"Set a stronger bootstrap password for {username}")
        if password and db.get(User, username) is None:
            db.add(User(username=username, password_hash=hasher.hash(password), role=role))
    for key, value in (("erp_mode", "healthy"), ("simulation", "stopped"),
                       ("factory_mode", "normal"), ("relay_paused", "false"),
                       ("factory_rate", "1"), ("integration_enabled", "true"), ("integration_max_attempts", "4")):
        if db.get(Setting, key) is None:
            db.add(Setting(key=key, value=value))
