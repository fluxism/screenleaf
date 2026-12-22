from contextlib import closing
from unittest.mock import Mock

import pytest

from screenleaf_app import service, startup
from screenleaf_app.store import Store

PASSWORD = "sample passphrase"


@pytest.fixture
def archive(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(service, "ROOT", tmp_path)
    monkeypatch.setattr(service, "locked", lambda: False)
    monkeypatch.setattr(service, "policy", lambda: {})
    cap = Mock(alive=True, once=False, window_stream=False, last_browser_report=0)
    monkeypatch.setattr(service, "Capture", Mock(return_value=cap))
    # No tests may contact the desktop wallet.
    monkeypatch.setattr(startup, "_wallet", Mock())
    monkeypatch.setattr(startup, "load_password", Mock(return_value=PASSWORD))
    path = tmp_path / "history.db"
    with closing(Store(path, PASSWORD, True)) as db:
        db.configure({"restore": True})
    return path


def launch():
    app = service.Service(lambda *_: None)
    return app, app.perform("status", {"startup": True})


def test_wallet_launch_and_explicit_lock(archive):
    startup.configure(archive, "wallet", PASSWORD)
    assert startup.preference(archive).read_text().strip() == "wallet"
    assert startup.preference(archive).stat().st_mode & 0o077 == 0
    startup.load_password.reset_mock()
    app, status = launch()
    assert status["unlocked"] and status["startedAutomatically"]
    assert status["config"]["restore"]
    assert PASSWORD not in str(status)
    app.cap.start.assert_called_once()
    app.stop()
    app.bootstrap()
    app.lock()
    assert not app.bootstrap()["unlocked"]
    app.perform("unlock", {"password": PASSWORD})
    assert app.cap is None
    assert service.Capture.call_count == 1
    startup.load_password.assert_called_once_with(archive)
    app.lock()


def test_prompt_launch_and_skip(archive):
    startup.configure(archive, "prompt")
    app, status = launch()
    assert status["startupPending"] and not status["unlocked"]
    with pytest.raises(ValueError):
        app.perform("unlock", {"password": "wrong passphrase"})
    assert app.perform("unlock", {"password": PASSWORD})["startedAutomatically"]
    app.lock()
    app, _ = launch()
    app.perform("unlock", {"password": PASSWORD, "skipRecording": True})
    assert app.db and not app.cap and not app.startup_pending
    app.lock()
    startup.load_password.assert_not_called()


def test_session_unlock_resumes_only_interrupted_capture(archive):
    startup.configure(archive, "wallet", PASSWORD)
    app, _ = launch()
    # A capture worker can stop on screen lock before the tray notices.
    app.cap.alive = False
    app.cap.state = "Locked"
    app.lock(session=True)
    assert app.resume_on_unlock and not app.bootstrap()["unlocked"]
    assert app.session_unlocked()
    assert app.bootstrap()["startedAutomatically"]
    assert not app.session_unlocked()
    app.lock()
    assert not app.session_unlocked() and not app.bootstrap()["unlocked"]
    assert service.Capture.call_count == 2


@pytest.mark.parametrize(
    "action", ["pause", "cancelled", "one-shot", "pause-while-locked"]
)
def test_no_unwanted_session_resume(archive, action):
    startup.configure(archive, "wallet", PASSWORD)
    app, _ = launch()
    if action == "pause":
        app.stop()
    elif action == "cancelled":
        app.cap.alive = False
        app.cap.state = "Permission cancelled"
    elif action == "one-shot":
        app.cap.once = True
    app.lock(session=True)
    if action == "pause-while-locked":
        app.stop()
    assert not app.session_unlocked() and not app.bootstrap()["unlocked"]
    service.Capture.assert_called_once()


def test_off_and_disable_wallet(archive):
    app, status = launch()
    assert not status["unlocked"] and not status["startupPending"]
    app.perform("unlock", {"password": PASSWORD})
    assert not app.cap
    for target in ("wallet", "off"):
        result = app.perform(
            "config", {"password": PASSWORD, "config": {}, "startupMode": target}
        )
        assert result["startupMode"] == startup.mode(archive) == target
    startup._wallet.assert_called_with(archive, None)
    app.lock()


def test_startup_respects_lock_policy_and_vault(archive, monkeypatch):
    startup.configure(archive, "wallet", PASSWORD)
    startup.load_password.reset_mock()
    monkeypatch.setattr(service.time, "sleep", lambda delay: None)
    monkeypatch.setattr(service, "locked", lambda: True)
    app, result = launch()
    assert not result["unlocked"] and result["startupPending"]
    startup.load_password.assert_not_called()
    monkeypatch.setattr(service, "locked", lambda: False)
    monkeypatch.setattr(service, "policy", lambda: {"disableCapture": True})
    app, result = launch()
    assert result["startupError"] and not app.cap
    app.db.configure({"qrTrust": "sample", "captureAll": False})
    app.lock()
    monkeypatch.setattr(service, "policy", lambda: {})
    app, result = launch()
    assert result["needsVault"] and not app.cap
    app.lock()
    service.Capture.assert_not_called()


def test_wallet_not_ready_or_unavailable(archive, monkeypatch):
    startup.configure(archive, "wallet", PASSWORD)
    monkeypatch.setattr(service.time, "sleep", lambda delay: None)
    startup.load_password.side_effect = [None, OSError(), PASSWORD]
    app, result = launch()
    assert result["startedAutomatically"]
    app.lock()
    startup.load_password.side_effect = None
    startup.load_password.return_value = "outdated passphrase"
    app, result = launch()
    assert result["startupPending"] and not result["unlocked"]
    assert app.perform("unlock", {"password": PASSWORD})["startedAutomatically"]
    app.lock()


def test_pause_cancels_pending_wallet_attempt(archive):
    startup.configure(archive, "wallet", PASSWORD)
    app = service.Service(lambda *_: None)

    def interrupted(path):
        app.stop()
        return PASSWORD

    startup.load_password.side_effect = interrupted
    assert not app.bootstrap()["unlocked"]
    assert not app.startup_pending
    service.Capture.assert_not_called()


def test_login_service_is_separate_from_wallet(archive, monkeypatch):
    assert startup.login_enabled() is None
    units = archive.parent / "config/systemd/user"
    wants = units / "graphical-session.target.wants"
    wants.mkdir(parents=True)
    unit = units / "screenleaf.service"
    unit.touch()
    link = wants / unit.name
    run = Mock()
    monkeypatch.setattr(startup.subprocess, "run", run)
    app, _ = launch()
    app.perform("unlock", {"password": PASSWORD})
    assert app.status()["startAtLogin"] is False
    with pytest.raises(ValueError):
        app.perform("config", dict(config={}, password="incorrect", startAtLogin=True))
    run.assert_not_called()
    for enabled, command in [(True, "enable"), (False, "disable")]:
        app.perform("config", dict(config={}, password=PASSWORD, startAtLogin=enabled))
        assert run.call_args.args[0] == [
            "systemctl",
            "--user",
            command,
            "screenleaf.service",
        ]
        if enabled:
            link.symlink_to(unit)
        else:
            link.unlink()
        assert app.status()["startAtLogin"] is enabled
    assert startup.mode(archive) == "off"
    startup._wallet.assert_not_called()
    app.lock()


def test_failed_wallet_enrollment_does_not_enable_recording(archive):
    startup.load_password.return_value = None
    with pytest.raises(ValueError, match="desktop wallet"):
        startup.configure(archive, "wallet", PASSWORD)
    assert startup.mode(archive) == "off"
    assert not startup.preference(archive).exists()
