"""LAN networking layer for multiplayer games.

Provides TCP server/client with length-prefixed JSON protocol,
background receive thread, and queue-based message polling.
"""

import json
import socket
import struct
import threading
import queue
from enum import Enum, auto
from typing import Optional, Callable


class ConnectionState(Enum):
    DISCONNECTED = auto()
    HOSTING = auto()
    CONNECTING = auto()
    CONNECTED = auto()
    IN_GAME = auto()
    ERROR = auto()


class NetworkManager:
    """Manages TCP networking for LAN multiplayer.

    Messages are length-prefixed JSON: 4-byte big-endian uint32 length + UTF-8 JSON payload.
    A background receive thread reads messages into a queue that the main thread polls each frame.
    """

    PORT = 46012
    BUFFER_SIZE = 65536

    def __init__(self):
        self.state: ConnectionState = ConnectionState.DISCONNECTED
        self.is_host: bool = False
        self._server_socket: Optional[socket.socket] = None
        self._conn: Optional[socket.socket] = None
        self._recv_thread: Optional[threading.Thread] = None
        self._incoming: queue.Queue = queue.Queue()
        self._lock: threading.Lock = threading.Lock()
        self.error_message: str = ""
        self.local_ip: str = ""
        self.peer_name: str = ""
        self.peer_lang: str = ""
        self.game_seed: Optional[int] = None

    def host_game(self, on_connected: Optional[Callable] = None):
        """Start hosting a game. Listens for a client connection on a background thread."""
        self.is_host = True
        self.local_ip = self._get_local_ip()

        self._server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server_socket.settimeout(1.0)
        self._server_socket.bind(("", self.PORT))
        self._server_socket.listen(1)
        self.state = ConnectionState.HOSTING

        def accept_loop():
            while self.state == ConnectionState.HOSTING:
                try:
                    conn, addr = self._server_socket.accept()
                    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    with self._lock:
                        self._conn = conn
                        self.state = ConnectionState.CONNECTED
                    self._start_recv_thread()
                    if on_connected:
                        on_connected()
                    return
                except socket.timeout:
                    continue
                except OSError:
                    with self._lock:
                        if self.state == ConnectionState.HOSTING:
                            self.state = ConnectionState.ERROR
                            self.error_message = "Server socket error"
                    return

        thread = threading.Thread(target=accept_loop, daemon=True)
        thread.start()

    def join_game(self, ip: str, on_connected: Optional[Callable] = None):
        """Connect to a host at the given IP address on a background thread."""
        self.is_host = False
        self.state = ConnectionState.CONNECTING

        def connect_thread():
            try:
                conn = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                conn.settimeout(5.0)
                conn.connect((ip, self.PORT))
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                conn.settimeout(None)
                with self._lock:
                    self._conn = conn
                    self.state = ConnectionState.CONNECTED
                self._start_recv_thread()
                if on_connected:
                    on_connected()
            except (socket.timeout, ConnectionRefusedError, OSError) as e:
                with self._lock:
                    self.state = ConnectionState.ERROR
                    self.error_message = str(e)

        thread = threading.Thread(target=connect_thread, daemon=True)
        thread.start()

    def send_message(self, msg: dict):
        """Send a JSON message to the peer. Called from the main thread."""
        if self._conn is None:
            return
        try:
            payload = json.dumps(msg, ensure_ascii=False).encode("utf-8")
            header = struct.pack("!I", len(payload))
            self._conn.sendall(header + payload)
        except OSError:
            with self._lock:
                self.state = ConnectionState.ERROR
                self.error_message = "Send failed"

    def poll_messages(self) -> list[dict]:
        """Drain and return all queued incoming messages. Non-blocking."""
        messages = []
        while True:
            try:
                messages.append(self._incoming.get_nowait())
            except queue.Empty:
                break
        return messages

    def send_handshake(self, name: str, lang: str):
        """Send handshake message with player info."""
        self.send_message({"type": "handshake", "name": name, "lang": lang, "version": 1})

    def send_deck_info(self, deck_data: dict):
        """Send serialized deck info to peer."""
        self.send_message({"type": "deck_info", "deck": deck_data})

    def send_deck_ready(self):
        """Signal that local deck selection is complete.

        If hosting, generates and includes a random seed for deterministic deck shuffling.
        """
        import random
        msg = {"type": "deck_ready"}
        if self.is_host:
            self.game_seed = random.randint(0, 2**31 - 1)
            msg["seed"] = self.game_seed
        self.send_message(msg)

    def send_deck_order(self, order_data: dict):
        """Send shuffled deck order (host only)."""
        self.send_message({"type": "deck_order", "data": order_data})

    def send_action(self, action_dict: dict):
        """Send a game action to the peer."""
        self.send_message({"type": "action", "action": action_dict})

    def send_disconnect(self):
        """Send disconnect notification to peer."""
        self.send_message({"type": "disconnect"})

    def disconnect(self):
        """Close the connection and clean up."""
        try:
            self.send_disconnect()
        except OSError:
            pass

        with self._lock:
            self.state = ConnectionState.DISCONNECTED

        if self._conn:
            try:
                self._conn.close()
            except OSError:
                pass
            self._conn = None

        if self._server_socket:
            try:
                self._server_socket.close()
            except OSError:
                pass
            self._server_socket = None

    def set_in_game(self):
        """Transition to IN_GAME state."""
        with self._lock:
            self.state = ConnectionState.IN_GAME

    # ========== Private Methods ==========

    def _start_recv_thread(self):
        """Start the background receive thread."""
        self._recv_thread = threading.Thread(target=self._recv_loop, daemon=True)
        self._recv_thread.start()

    def _recv_loop(self):
        """Background thread: reads length-prefixed JSON messages from the socket."""
        while True:
            with self._lock:
                if self.state in (ConnectionState.DISCONNECTED, ConnectionState.ERROR):
                    return
                conn = self._conn

            if conn is None:
                return

            try:
                header = self._recv_exact(conn, 4)
                if header is None:
                    with self._lock:
                        if self.state not in (ConnectionState.DISCONNECTED, ConnectionState.ERROR):
                            self.state = ConnectionState.ERROR
                            self.error_message = "Connection closed by peer"
                    return

                length = struct.unpack("!I", header)[0]
                if length > 10 * 1024 * 1024:  # 10MB sanity limit
                    with self._lock:
                        self.state = ConnectionState.ERROR
                        self.error_message = "Message too large"
                    return

                payload = self._recv_exact(conn, length)
                if payload is None:
                    with self._lock:
                        if self.state not in (ConnectionState.DISCONNECTED, ConnectionState.ERROR):
                            self.state = ConnectionState.ERROR
                            self.error_message = "Connection closed during message"
                    return

                msg = json.loads(payload.decode("utf-8"))
                self._incoming.put(msg)

            except (OSError, json.JSONDecodeError) as e:
                with self._lock:
                    if self.state not in (ConnectionState.DISCONNECTED, ConnectionState.ERROR):
                        self.state = ConnectionState.ERROR
                        self.error_message = str(e)
                return

    @staticmethod
    def _recv_exact(conn: socket.socket, n: int) -> Optional[bytes]:
        """Read exactly n bytes from the socket. Returns None on connection close."""
        data = b""
        while len(data) < n:
            chunk = conn.recv(n - len(data))
            if not chunk:
                return None
            data += chunk
        return data

    @staticmethod
    def _get_local_ip() -> str:
        """Get the local LAN IP address."""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except OSError:
            return "127.0.0.1"
