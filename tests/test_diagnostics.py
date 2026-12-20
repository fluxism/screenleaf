import os
import subprocess
import sys


def run_desktop(tmp_path, code):
    # Test global exception and fault hooks without installing them in pytest.
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "from screenleaf_app import diagnostics as d\nd.start()\n" + code,
        ],
        env={**os.environ, "SCREENLEAF_HOME": str(tmp_path)},
        capture_output=True,
        timeout=15,
    )


def test_private_diagnostics(tmp_path):
    result = run_desktop(
        tmp_path,
        """
import threading
def worker():
    raise ValueError("private-fake-key")
thread = threading.Thread(target=worker)
thread.start()
thread.join()
raise RuntimeError("private-fake-title")
""",
    )
    assert result.returncode == 1
    folder = tmp_path / "logs"
    debug = (folder / "debug.log").read_text()
    assert "worker failed: ValueError" in debug
    assert "uncaught failed: RuntimeError" in debug
    assert ":worker" in debug
    for path in [folder, *folder.iterdir()]:
        assert not path.stat().st_mode & 0o077
        if path.is_file():
            assert "private-fake" not in path.read_text()


def test_diagnostic_rotation_and_restart(tmp_path):
    result = run_desktop(
        tmp_path,
        """
d.log.handlers[-1].maxBytes = 512
for n in range(100):
    d.log.debug("test %d", n)
d.faulthandler.dump_traceback(file=d._crash_stream)
""",
    )
    assert result.returncode == 0, result.stderr
    folder = tmp_path / "logs"
    assert len(list(folder.glob("debug.log*"))) == 3
    assert "test 99" in (folder / "debug.log").read_text()
    assert run_desktop(tmp_path, "").returncode == 0
    crash = (folder / "crash.log").read_text()
    assert crash.count("Session ") == 2
    assert "<module>" in crash


def test_unwritable_log_directory_does_not_block_startup(tmp_path):
    (tmp_path / "logs").touch()
    result = run_desktop(tmp_path, "print('ready')")
    assert result.returncode == 0 and b"ready" in result.stdout
