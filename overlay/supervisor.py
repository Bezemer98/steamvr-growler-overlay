"""Start the Growler runtime only while the configured DCS process exists."""
import argparse
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

from .windows_process import ChildJob, exclusive_supervisor, find_instances, join_child_job

LOG = logging.getLogger(__name__)
PORTS = {"server": ("0.0.0.0", 44321, socket.SOCK_STREAM),
         "client": ("127.0.0.1", 44324, socket.SOCK_DGRAM)}


def port_available(role):
    host, port, kind = PORTS[role]
    with socket.socket(socket.AF_INET, kind) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind((host, port))
        except OSError as exc:
            if exc.winerror in (10013, 10048):
                return False
            raise
    return True


class Supervisor:
    def __init__(self, role, launch, port_check=port_available, clock=time.monotonic):
        self.role, self.launch, self.port_check, self.clock = role, launch, port_check, clock
        self.identity = self.child = None
        self.retry_at, self.failures, self.started_at = 0, 0, 0
        self.status = None

    def report(self, message):
        if message != self.status:
            LOG.info(message)
            self.status = message

    def stop_child(self):
        if self.child is not None:
            self.child.stop()
            self.child = None

    def failed(self, now):
        self.failures = min(self.failures + 1, 7)
        delay = min(60, 2 ** self.failures)
        self.retry_at = now + delay
        self.report(f"Retrying {self.role} runtime in {delay} seconds")

    def step(self, instances):
        identity = instances[0] if len(instances) == 1 else None
        if identity != self.identity:
            self.stop_child()
            self.identity = identity
            self.retry_at, self.failures = 0, 0
        if identity is None:
            self.report("Multiple configured DCS instances; automation suspended" if instances else
                        "Waiting for the configured DCS process")
            return
        now = self.clock()
        if self.child is not None:
            code = self.child.poll()
            if code is None:
                return
            LOG.warning("%s runtime exited with code %s", self.role, code)
            self.stop_child()
            if now - self.started_at >= 120:
                self.failures = 0
            self.failed(now)
        if now < self.retry_at:
            return
        if not self.port_check(self.role):
            self.report(f"Port {PORTS[self.role][1]} occupied by an external listener; ownership and health unverified")
            self.retry_at = now + 5
            return
        try:
            self.child = self.launch()
        except OSError:
            LOG.exception("Unable to launch the %s runtime", self.role)
            self.failed(now)
        else:
            self.started_at = now
            self.report(f"Started owned {self.role} runtime for DCS PID {identity[0]}")


def server_bridge_enabled(config):
    marker = Path(config["dcs_profile"]) / "Scripts" / "Hooks" / "Growler_EW.transport"
    try:
        return marker.read_text(encoding="ascii").strip() == "tls"
    except FileNotFoundError:
        return True  # Existing TLS installations have no marker.


def run_child(config, job):
    join_child_job(job)
    stop = threading.Event()

    def watch_parent():
        try:
            if sys.stdin is not None:
                sys.stdin.read(1)
        finally:
            stop.set()

    threading.Thread(target=watch_parent, daemon=True).start()
    if config["role"] == "server":
        if not server_bridge_enabled(config):
            return
        from server.bridge import main as bridge

        bridge(["--cert", config["certificate"], "--key", config["private_key"]], stop_event=stop)
    else:
        from .native_panel import run
        from .settings import load_settings

        profile = Path(config["connection"])
        return run(load_settings(profile), profile, stop_event=stop)


def supervise(config, path):
    with exclusive_supervisor(config["role"]):
        supervisor = Supervisor(config["role"], lambda: ChildJob(config, path))
        stop_file = path.with_suffix(".stop")
        discovery_failures = 0
        LOG.info("Supervising %s for Saved Games profile %s", config["dcs_executable"], config["dcs_profile"])
        try:
            while not stop_file.exists():
                if config["role"] == "server" and not server_bridge_enabled(config):
                    LOG.info("Growler TLS bridge disabled by the server EW transport selection")
                    break
                try:
                    instances = find_instances(config)
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    discovery_failures += 1
                    if discovery_failures >= 3:
                        supervisor.stop_child()
                    supervisor.report(f"DCS process discovery failed: {type(exc).__name__}")
                else:
                    discovery_failures = 0
                    if stop_file.exists():
                        break
                    supervisor.step(instances)
                time.sleep(2)
        finally:
            supervisor.stop_child()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--child-job")
    args = parser.parse_args()
    path = args.config.resolve()
    log_path = path.with_name(path.stem + (".runtime.log" if args.child_job else ".log"))
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[RotatingFileHandler(log_path, maxBytes=512 * 1024, backupCount=3, encoding="utf-8")],
    )
    try:
        config = json.loads(path.read_text(encoding="utf-8-sig"))
        if args.child_job:
            return run_child(config, args.child_job)
        supervise(config, path)
    except Exception:
        LOG.exception("Growler automation failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
