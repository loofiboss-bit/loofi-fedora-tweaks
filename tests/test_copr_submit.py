"""COPR submission must fail closed without leaking API details."""

from unittest.mock import Mock

from scripts.copr_submit import submit

TARGETS = ["fedora-44-x86_64", "fedora-45-x86_64"]


def test_check_only_never_uploads():
    proxy = Mock()
    assert submit(proxy, "owner", "project", TARGETS, None) == 0
    proxy.check_before_build.assert_called_once_with(
        "owner", "project", buildopts={"chroots": TARGETS, "progress_callback": None}
    )
    proxy.create_from_file.assert_not_called()


def test_denied_preflight_stops_before_upload(capsys):
    proxy = Mock()
    error = RuntimeError("private response")
    error.result = {"__response__": Mock(status_code=401)}
    proxy.check_before_build.side_effect = error
    assert submit(proxy, "owner", "project", TARGETS, "pkg.src.rpm") == 1
    proxy.create_from_file.assert_not_called()
    out, err = capsys.readouterr()
    assert not out and "HTTP 401" in err and "private response" not in err


def test_submit_once_and_print_only_id(capsys):
    proxy = Mock()
    proxy.create_from_file.return_value.id = 42
    assert submit(proxy, "owner", "project", TARGETS, "pkg.src.rpm") == 0
    proxy.create_from_file.assert_called_once_with(
        "owner", "project", path="pkg.src.rpm", buildopts={"chroots": TARGETS}
    )
    assert capsys.readouterr().out == "42\n"


def test_invalid_response_does_not_retry(capsys):
    proxy = Mock()
    proxy.create_from_file.return_value.id = None
    assert submit(proxy, "owner", "project", TARGETS, "pkg.src.rpm") == 1
    proxy.create_from_file.assert_called_once()
    out, err = capsys.readouterr()
    assert not out and "upload failed" in err
