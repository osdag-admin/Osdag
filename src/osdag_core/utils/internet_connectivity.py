"""Internet connectivity check.
"""
import threading
import urllib.request

CHECK_URL = "http://www.google.com"


def is_online(timeout_ms=5000, url=CHECK_URL) -> bool:
    """
    Blocking one-time check. Returns True if internet is available.

    returns
    ---

    bool:
        `True` if `url` answers without an error within the timeout, `False` otherwise.
    """
    try:
        with urllib.request.urlopen(url, timeout=timeout_ms / 1000):
            return True
    except Exception:  # any failure (no network, DNS, timeout, HTTP error) means offline
        return False


class InternetConnectivity:
    """
    Tracks the connectivity status.

    `on_status_changed(bool)` is called whenever the status changes
    (offline → online or online → offline). During monitoring it is called
    from the monitoring thread, not the caller's thread.
    """

    def __init__(self, check_interval_ms=5000, on_status_changed=None, url=CHECK_URL):
        self._check_interval = check_interval_ms
        self._on_status_changed = on_status_changed
        self._url = url
        self._is_online = None
        self._stop = None  # threading.Event of the running monitor, if any

    def is_online(self, timeout_ms=5000) -> bool:
        """Blocking one-time check. Does not touch the tracked status."""
        return is_online(timeout_ms, self._url)

    def check_once(self, timeout_ms=5000) -> bool:
        """Check now, update the tracked status and notify if it changed."""
        success = is_online(timeout_ms, self._url)
        if success != self._is_online:
            self._is_online = success
            if self._on_status_changed:
                self._on_status_changed(success)
        return success

    def start_monitoring(self):
        """
        Start periodic monitoring in a background thread.

        Checks immediately, then every `check_interval_ms` milliseconds.
        """
        if self._stop is not None and not self._stop.is_set():
            return  # already monitoring
        stop = self._stop = threading.Event()
        threading.Thread(target=self._monitor, args=(stop,), daemon=True).start()

    def stop_monitoring(self):
        """Stop periodic monitoring."""
        if self._stop is not None:
            self._stop.set()

    def _monitor(self, stop):
        while not stop.is_set():
            self.check_once()
            stop.wait(self._check_interval / 1000)

