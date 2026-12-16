"""Renders started from the panel run in a background Blender, with the same command
tools/kit.py uses (`blender SNAPSHOT.blend -b --python factorio_rig.py -- render ...`), so
the UI stays responsive. A thread reads the rig's log for progress; the operator polls it."""
import re
import subprocess
import threading

DIR_LINE = re.compile(r"^\[factorio-rig\]\s+(\S+) \[\w+\] dir (\d+/\d+):")    # one per layer and direction
current = None          # the running or last Job


class Job:
    def __init__(self, steps, total, entity_file):
        self.steps = steps                 # [(label, command)]
        self.total = max(1, int(total))    # renders the rig will log ("... dir k/n: ...")
        self.entity_file = entity_file
        self.done = 0
        self.status = "starting Blender"
        self.log = []
        self.error = None
        self.cancelled = False
        self.finished = False
        self._proc = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    @property
    def fraction(self):
        return min(1.0, self.done / self.total)

    def start(self):
        self._thread.start()
        return self

    def cancel(self):
        self.cancelled = True
        p = self._proc
        if p is not None and p.poll() is None:
            p.terminate()

    def _run(self):
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            for label, cmd in self.steps:
                if self.cancelled:
                    break
                self.status = label
                self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                              errors="replace", creationflags=flags)
                for line in self._proc.stdout:
                    line = line.rstrip()
                    if not line:
                        continue
                    self.log = (self.log + [line])[-60:]
                    m = DIR_LINE.match(line)
                    if m:
                        self.done += 1
                        self.status = f"{m.group(1)} dir {m.group(2)}"
                code = self._proc.wait()
                if self.cancelled:
                    break
                if code != 0:
                    tail = [ln for ln in self.log if "Error" in ln or "error" in ln][-3:] or self.log[-3:]
                    self.error = f"{label} failed (exit {code}): " + " | ".join(tail)
                    break
        except Exception as e:             # Blender missing, folder not writable ...
            self.error = f"{type(e).__name__}: {e}"
        finally:
            self.finished = True


def running():
    return current is not None and not current.finished


def start(steps, total, entity_file):
    global current
    if running():
        raise RuntimeError("a render is already running")
    current = Job(steps, total, entity_file).start()
    return current


def cancel():
    if running():
        current.cancel()
