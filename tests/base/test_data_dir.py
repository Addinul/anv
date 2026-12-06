"""R18: a mangled ANV_DATA_DIR falls back to /home/data on the server."""

from pathlib import Path

from anv.datadir import resolve_data_dir


def test_posix_rejects_windows_style_path():
    assert resolve_data_dir("C:/Program Files/Git/home/data", posix=True) \
        == Path("/home/data")


def test_posix_keeps_absolute_path():
    assert resolve_data_dir("/home/data", posix=True) == Path("/home/data")


def test_unset_uses_default():
    assert resolve_data_dir(None, posix=True) == Path("/home/data")


def test_windows_rehearsal_path_allowed_off_posix():
    assert resolve_data_dir("C:/tmp/rehearsal", posix=False) \
        == Path("C:/tmp/rehearsal")
