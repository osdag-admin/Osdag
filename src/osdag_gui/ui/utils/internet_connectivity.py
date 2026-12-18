"""Qt wrapper around osdag_core's internet connectivity check.

All the checking logic lives in osdag_core.utils.internet_connectivity.
This class only adds what needs Qt: the `online_status_changed` signal
(always emitted on the GUI thread) and an `is_online()` that keeps the
event loop running while it waits.
"""
import threading

from PySide6.QtCore import QObject, QTimer, Signal, QEventLoop, Qt

from osdag_core.utils.internet_connectivity import InternetConnectivity as CoreInternetConnectivity


class _Probe(QObject):
    finished = Signal()


class InternetConnectivity(QObject):
    online_status_changed = Signal(bool)
    _status_from_monitor = Signal(bool)  # emitted from the core monitoring thread

    def __init__(self, check_interval_ms=5000, parent=None):
        super().__init__(parent)
        # Queued: hop from the monitoring thread to this object's (GUI) thread.
        self._status_from_monitor.connect(self.online_status_changed, Qt.QueuedConnection)
        self._core = CoreInternetConnectivity(check_interval_ms, self._status_from_monitor.emit)

    def start_monitoring(self):
        """
        Start periodic monitoring. Always know the current connectivity without manually checking.
        Feasible for Osdag Web Application.

        Notify when the online status changes (from offline → online or online → offline).
        Connect `online_status_changed` to any slot/function to react to connectivity changes.
        """
        self._core.start_monitoring()

    def stop_monitoring(self):
        """Stop periodic monitoring."""
        self._core.stop_monitoring()

    def is_online(self, timeout_ms=5000) -> bool:
        """
        Synchronous one-time check. Returns True if internet is available.

        The check runs in a worker thread while a local event loop spins,
        so the GUI stays responsive during the wait.

        returns
        ---

        bool:
            `True` if internet is available, `False` otherwise.
        """
        loop = QEventLoop()
        probe = _Probe()
        probe.finished.connect(loop.quit, Qt.QueuedConnection)
        result = []

        def work():
            result.append(self._core.is_online(timeout_ms))
            try:
                probe.finished.emit()
            except RuntimeError:  # Qt objects already gone (app closing)
                pass

        # Quit the loop after timeout
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(timeout_ms)

        threading.Thread(target=work, daemon=True).start()
        loop.exec()
        timer.stop()

        return result[0] if result else False
