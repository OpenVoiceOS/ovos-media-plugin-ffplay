"""A fake ffplay process, for tests that must not start the real binary.

The fake runs until a test ends it. Like a real process, it exits on its own
thread: `exit()`, `kill()` and `terminate()` only post the exit code, and the
caller sees the exit through `poll()` or `wait()`.
"""
import itertools
import queue
import subprocess
import threading
from types import SimpleNamespace
from unittest.mock import patch

import ovos_media_plugin_ffplay.ffplay as ffplay_engine

TIMEOUT = 5.0


class FakeStderr:
    """The stderr pipe: yields the lines of the process until it exits."""

    def __init__(self):
        self._lines = queue.Queue()

    def write(self, line):
        self._lines.put(line)

    def __iter__(self):
        while (line := self._lines.get()) is not None:
            yield line
            self._lines.task_done()

    def drained(self):
        """True when the reader handled each line."""
        return not self._lines.unfinished_tasks

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeProcess:
    _pids = itertools.count(1000)

    def __init__(self):
        self.pid = next(self._pids)
        self.returncode = None
        self.signals = []
        self.stderr = FakeStderr()
        self.commanded = threading.Event()
        # a test sets it to block the plugin's monitor thread after the exit
        self.hold = None
        self.at_hold = threading.Event()
        self._codes = queue.Queue()
        self._exited = threading.Condition()
        self.worker = threading.Thread(target=self._run, daemon=True,
                                       name=f"fake-ffplay-{self.pid}")
        self.worker.start()

    @property
    def running(self):
        return not self.commanded.is_set()

    def _run(self):
        code = self._codes.get()
        self.stderr.write(None)  # the end of the pipe
        with self._exited:
            self.returncode = code
            self._exited.notify_all()

    def exit(self, code):
        """End the process with exit code `code`; the first call wins."""
        self.commanded.set()
        self._codes.put(code)

    def terminate(self):
        self.exit(-15)

    def kill(self):
        self.exit(-9)

    def send_signal(self, sig):
        self.signals.append(sig)

    def poll(self):
        with self._exited:
            code = self.returncode
        return self._seen_by_watcher(code)

    def _seen_by_watcher(self, code):
        """Block the first thread other than the main one that sees the
        exit, while `hold` is set: it is the monitor of the plugin."""
        if (code is not None and self.hold is not None
                and threading.current_thread() is not threading.main_thread()
                and not self.at_hold.is_set()):
            self.at_hold.set()
            if not self.hold.wait(TIMEOUT):
                raise AssertionError("monitor was not released")
        return code

    def wait(self, timeout=None):
        """Block until the exit. A thread other than the main one waits
        without a limit: it is the monitor of the plugin, and it ends when
        the test ends the process."""
        unlimited = threading.current_thread() is not threading.main_thread()
        with self._exited:
            if not self._exited.wait_for(lambda: self.returncode is not None,
                                         None if unlimited else TIMEOUT):
                raise AssertionError(f"fake process {self.pid} did not exit "
                                     f"within {TIMEOUT}s")
            code = self.returncode
        return self._seen_by_watcher(code)


class RecordingThread(threading.Thread):
    """The engine's Thread, recorded so that settle() can wait for it."""
    started = []

    def start(self):
        RecordingThread.started.append(self)
        super().start()


class FakePopen:
    """Stand-in for `subprocess.Popen` that records every process it makes."""

    def __init__(self):
        self.processes = []
        self.fail_next = None  # the exception that the next spawn raises
        RecordingThread.started = []

    def __call__(self, cmd, **kwargs):
        if self.fail_next is not None:
            error, self.fail_next = self.fail_next, None
            raise error
        process = FakeProcess()
        process.cmd = cmd
        self.processes.append(process)
        return process

    def patch(self):
        """Patch the `subprocess` and `threading` of the engine; returns
        the started patcher."""
        patcher = patch.multiple(
            ffplay_engine,
            subprocess=SimpleNamespace(Popen=self, DEVNULL=subprocess.DEVNULL,
                                       PIPE=subprocess.PIPE),
            threading=SimpleNamespace(**{**vars(threading),
                                         "Thread": RecordingThread}))
        patcher.start()
        return patcher

    def end_all(self):
        """Release every held fake, then wait for its threads to end."""
        for process in self.processes:
            if process.hold is not None:
                process.hold.set()
            process.exit(0)
        for thread in [p.worker for p in self.processes] + RecordingThread.started:
            thread.join(TIMEOUT)
            assert not thread.is_alive(), f"{thread.name} still runs"

    def settle(self):
        """Wait for every monitor that can still report.

        The monitor of a running process waits for it, so it is not joined.
        """
        ended = RecordingThread.started[:-1]
        if self.processes and not self.processes[-1].running:
            ended = RecordingThread.started
        for thread in ended:
            thread.join(TIMEOUT)
            assert not thread.is_alive(), f"{thread.name} did not end"
