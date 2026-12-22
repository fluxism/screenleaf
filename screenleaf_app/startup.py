"""Per-archive startup preference and optional desktop Secret Service entry."""

import os
import secrets
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path


def login_enabled():
    """Check the user unit installed by setup.sh without blocking the tray."""
    config = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    units = config / "systemd/user"
    if not (units / "screenleaf.service").is_file():
        return None
    return (units / "graphical-session.target.wants/screenleaf.service").is_file()


def set_login(enabled):
    if not isinstance(enabled, bool) or login_enabled() is None:
        raise ValueError("Install desktop integration with ./setup.sh --desktop first.")
    # Leave this recording session alone. The change applies at next login.
    try:
        subprocess.run(
            [
                "systemctl",
                "--user",
                "enable" if enabled else "disable",
                "screenleaf.service",
            ],
            check=True,
            capture_output=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        raise ValueError("Could not change the Screenleaf login service.") from None


def preference(archive):
    return archive.with_name("record-on-startup")


def mode(archive):
    try:
        value = preference(archive).read_text().strip()
    except (OSError, UnicodeError):
        return "off"
    return value if value in ("prompt", "wallet") else "off"


def attributes(archive):
    return {"application": "Screenleaf startup", "archive": str(archive.resolve())}


def load_password(archive):
    """Do not prompt for the wallet during login. Fall back to normal unlock."""
    import secretstorage

    with closing(secretstorage.dbus_init()) as bus:
        collection = secretstorage.Collection(bus)
        if not collection.is_locked():
            for item in collection.search_items(attributes(archive)):
                return item.get_secret().decode()
    return None


def _wallet(archive, password):
    import secretstorage

    with closing(secretstorage.dbus_init()) as bus:
        collection = secretstorage.get_default_collection(bus)
        if collection.is_locked() and collection.unlock():
            raise ValueError("Desktop wallet stayed locked")
        attrs = attributes(archive)
        if password is None:
            for item in list(collection.search_items(attrs)):
                item.delete()
        else:
            collection.create_item(
                "Screenleaf archive startup", attrs, password.encode(), replace=True
            )


def configure(archive, value, password=None):
    if value not in ("off", "prompt", "wallet"):
        raise ValueError("Invalid startup preference")
    if value == "wallet" and not password:
        raise ValueError("Confirm your archive passphrase to use the desktop wallet")
    dest = preference(archive)
    previous = mode(archive)
    if value == previous and value != "wallet":
        return
    if value == "wallet" or previous == "wallet":
        try:
            _wallet(archive, password if value == "wallet" else None)
            if value == "wallet" and not secrets.compare_digest(
                (load_password(archive) or "").encode(), password.encode()
            ):
                raise ValueError("Could not verify the saved entry")
        except Exception:
            raise ValueError("Unlock your desktop wallet and try again.") from None
    if value == "off":
        dest.unlink(missing_ok=True)
    else:
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            path = Path(tmp) / dest.name
            path.touch(mode=0o600)
            path.write_text(value + "\n")
            os.replace(path, dest)


def setup():
    """Enroll an existing archive without interrupting a running capture."""
    import resource

    from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMessageBox

    from .store import ROOT, Store, capture_all

    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    app = QApplication([])
    app.setApplicationName("Screenleaf")
    title = "Screenleaf · Automatic recording"
    path = ROOT / "history.db"
    if not path.is_file():
        QMessageBox.warning(None, title, "Create your Screenleaf archive first.")
        return 1
    if login_enabled() is None:
        QMessageBox.warning(
            None, title, "Install desktop integration with ./setup.sh --desktop first."
        )
        return 1
    prompt = QInputDialog()
    prompt.setWindowTitle(title)
    prompt.setLabelText(
        "Enter your archive passphrase to save it in the desktop wallet.\n"
        "Screenleaf will start at Plasma login and record on launch using your current profile.\n"
        "This includes any automatic uploads you enabled."
    )
    prompt.setTextEchoMode(QLineEdit.Password)
    prompt.setOkButtonText("Save in wallet")
    while prompt.exec():
        password = prompt.textValue()
        prompt.setTextValue("")
        try:
            db = Store(path, password)
        except ValueError:
            QMessageBox.warning(
                None, title, "Could not unlock the archive. Check the passphrase."
            )
            continue
        try:
            cfg = db.settings
            if cfg["qrTrust"] and not capture_all(cfg):
                QMessageBox.information(
                    None,
                    title,
                    "Your separate QR vault passphrase will still be required.",
                )
            if cfg["screens"] and cfg["level"] != 0 and not cfg["restore"]:
                if (
                    QMessageBox.question(
                        None,
                        title,
                        "Request reusable KDE screen permission on the next start?",
                    )
                    == QMessageBox.Yes
                ):
                    db.configure({"restore": True})
            configure(path, "wallet", password)
            if not login_enabled():
                set_login(True)
        except ValueError as exc:
            QMessageBox.warning(None, title, str(exc))
            continue
        finally:
            db.close()
        print("Screenleaf startup wallet entry verified.", flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(setup())
