import asyncio
import fcntl
import ipaddress
import os
import select
import socket
import shutil
import subprocess
from functools import partial
from pathlib import Path

import uvicorn

from preferences import PATH, TAIL, settings

port = int(os.getenv("ASR_PORT", "8765"))
host = "127.0.0.1"


def lan_ip():
    import socket

    import psutil

    candidates = [
        a.address
        for name, addrs in psutil.net_if_addrs().items()
        if name.startswith("en")
        for a in addrs
        if a.family == socket.AF_INET
        and any(
            ipaddress.ip_address(a.address) in ipaddress.ip_network(n)
            for n in ("10.0.0.0/8", "192.168.0.0/16", "172.16.0.0/12")
        )
    ]
    return candidates[0] if candidates else None


def tail_ip():
    cli = (
        shutil.which("tailscale")
        or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
    )
    try:
        address = subprocess.check_output(
            [cli, "ip", "-4"], timeout=4, stderr=subprocess.DEVNULL, text=True
        ).strip()
        if ipaddress.ip_address(address) in TAIL:
            return address
    except (ValueError, OSError, subprocess.SubprocessError):
        pass
    return None


class ChangeMonitor:
    def __init__(self):
        self.loop = asyncio.get_running_loop()
        self.changed = asyncio.Event()
        self.changed.set()
        self.files = select.kqueue()
        self.directory = os.open(PATH.parent, os.O_EVTONLY)
        self.config = None
        self.watch(self.directory)
        self.watch_settings()
        self.routes = socket.socket(socket.AF_ROUTE, socket.SOCK_RAW, socket.AF_INET)
        self.routes.setblocking(False)
        self.loop.add_reader(self.files.fileno(), self.file_changed)
        self.loop.add_reader(self.routes.fileno(), self.route_changed)

    def watch(self, fd):
        flags = select.KQ_NOTE_WRITE | select.KQ_NOTE_DELETE | select.KQ_NOTE_RENAME
        event = select.kevent(fd, filter=select.KQ_FILTER_VNODE,
                              flags=select.KQ_EV_ADD | select.KQ_EV_CLEAR, fflags=flags)
        self.files.control([event], 0)

    def watch_settings(self):
        if self.config is not None:
            os.close(self.config)
            self.config = None
        try:
            self.config = os.open(PATH, os.O_EVTONLY)
        except FileNotFoundError:
            return
        self.watch(self.config)

    def file_changed(self):
        # Swift replaces settings.json atomically. Reattach to its new inode.
        events = self.files.control(None, 8, 0)
        if not events:
            return
        try:
            inode = PATH.stat().st_ino
        except FileNotFoundError:
            inode = None
        old = os.fstat(self.config).st_ino if self.config is not None else None
        if inode != old or any(e.ident == self.config for e in events):
            self.watch_settings()
            self.changed.set()

    def route_changed(self):
        try:
            packet = self.routes.recv(65536)
        except BlockingIOError:
            return
        # Darwin RTM_NEWADDR, RTM_DELADDR and RTM_IFINFO.
        if len(packet) >= 4 and packet[3] in (12, 13, 14):
            self.changed.set()

    def close(self):
        self.loop.remove_reader(self.routes.fileno())
        self.loop.remove_reader(self.files.fileno())
        self.routes.close()
        self.files.close()
        os.close(self.directory)
        if self.config is not None:
            os.close(self.config)


class LocalServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets)
        self.listeners = {}
        self.stopping = asyncio.Event()
        self.changes = ChangeMonitor()
        self.watch = asyncio.create_task(self.network())

    async def main_loop(self):
        # No request cap or supervisor callbacks. Date is generated per response.
        self.server_state.default_headers = self.config.encoded_headers
        if not self.should_exit:
            await self.stopping.wait()

    def handle_exit(self, sig, frame):
        super().handle_exit(sig, frame)
        if hasattr(self, "stopping"):
            self.changes.loop.call_soon_threadsafe(self.stopping.set)

    async def network(self):
        # Share the same application, job queue and connection shutdown handling.
        factory = partial(
            self.config.http_protocol_class,
            config=self.config,
            server_state=self.server_state,
            app_state=self.lifespan.state,
        )
        retry = None
        while True:
            try:
                await asyncio.wait_for(self.changes.changed.wait(), retry)
            except TimeoutError:
                pass
            self.changes.changed.clear()
            retry = None
            try:
                prefs = settings()
            except (OSError, ValueError, TypeError):
                continue
            if server.idle != prefs["idle"]:
                server.idle = prefs["idle"]
                server.work_available.set()
            server.default_mode = prefs["mode"]
            for kind, resolve in [("lan", lan_ip), ("tail", tail_ip)]:
                addr = await asyncio.to_thread(resolve) if prefs[kind] else None
                if kind in self.listeners and addr != server.addresses.get(kind):
                    server.addresses.pop(kind, None)
                    listener = self.listeners.pop(kind)
                    listener.close()
                    await listener.wait_closed()
                    self.servers.remove(listener)
                if addr and kind not in self.listeners:
                    try:
                        listener = await asyncio.get_running_loop().create_server(
                            factory, addr, port
                        )
                        self.listeners[kind] = listener
                        self.servers.append(listener)
                        server.addresses[kind] = addr
                    except OSError:
                        retry = 30

    async def shutdown(self, sockets=None):
        self.watch.cancel()
        await asyncio.gather(self.watch, return_exceptions=True)
        self.changes.close()
        await super().shutdown(sockets)


with Path(".state/lock").open("a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    import server

    LocalServer(
        uvicorn.Config(
            server.app,
            host=host,
            port=port,
            proxy_headers=False,
            access_log=False,
            date_header=False,
            timeout_graceful_shutdown=3,
        )
    ).run()
