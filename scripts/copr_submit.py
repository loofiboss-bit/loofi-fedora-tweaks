"""Check COPR build access and optionally submit one SRPM, returning its ID."""

import argparse
import os
import sys


def submit(proxy, owner, project, chroots, srpm):
    stage = "preflight"
    try:
        # The COPR client removes progress_callback from the preflight options.
        proxy.check_before_build(
            owner, project, buildopts={"chroots": chroots, "progress_callback": None}
        )
        print("COPR build permission and chroots verified", file=sys.stderr)
        if srpm is None:
            return 0

        stage = "upload"
        build = proxy.create_from_file(
            owner, project, path=srpm, buildopts={"chroots": chroots}
        )
        if type(build.id) is not int or build.id <= 0:
            raise ValueError("Invalid COPR build ID")
        print(build.id)
        return 0
    except Exception as exc:
        # Never log raw API responses or exceptions containing request details.
        response = getattr(exc, "result", {}).get("__response__")
        status = getattr(response, "status_code", None)
        reason = f"HTTP {status}" if isinstance(status, int) else type(exc).__name__
        hint = (
            "Check COPR credentials, project permissions and chroots."
            if stage == "preflight"
            else "Check COPR for an existing build before retrying."
        )
        print(f"::error::COPR {stage} failed ({reason}). {hint}", file=sys.stderr)
        return 1


def main():
    from copr.v3 import Client

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chroot", action="append", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check-only", action="store_true")
    mode.add_argument("--srpm")
    args = parser.parse_args()
    client = Client.create_from_config_file()
    return submit(
        client.build_proxy,
        os.environ["COPR_OWNER"],
        os.environ["COPR_PROJECT"],
        args.chroot,
        args.srpm,
    )


if __name__ == "__main__":
    sys.exit(main())
