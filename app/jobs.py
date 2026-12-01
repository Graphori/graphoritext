"""Tarefas fora da thread gráfica, com progresso e cancelamento cooperativo."""
import threading
import time
from PySide6.QtCore import QObject, Signal, QRunnable

from core import Cancelled


class Signals(QObject):
    done = Signal(object)
    error = Signal(str)
    cancelled = Signal()
    progress = Signal(int)


class Job(QRunnable):
    """Executa fn(progress) ou fn(progress, cancel) em segundo plano.

    ``cancel()`` devolve True depois de solicitado; os motores consultam essa
    função entre lotes e levantam Cancelled sem alterar dados."""

    def __init__(self, fn, cancellable=False):
        super().__init__()
        self.fn = fn; self.signals = Signals(); self.cancellable = cancellable
        self._cancel = threading.Event()
        self.setAutoDelete(False)

    def cancel(self):
        self._cancel.set()

    def is_cancelled(self):
        return self._cancel.is_set()

    def run(self):
        last = {'v': None, 't': 0.0}

        def progress(v):
            if self._cancel.is_set():
                raise Cancelled('Operação cancelada pelo usuário.')
            # Emissões em excesso saturam a fila da thread gráfica (medido: a
            # interface ficava ~2 s sem responder). Só emite quando o
            # percentual muda e, no máximo, a cada 80 ms.
            v = int(v); t = time.monotonic()
            if v != last['v'] and (t - last['t'] >= 0.08 or v >= 100):
                last['v'] = v; last['t'] = t
                self.signals.progress.emit(v)
        try:
            result = self.fn(progress, self.is_cancelled) if self.cancellable else self.fn(progress)
        except Cancelled:
            self.signals.cancelled.emit(); return
        except Exception as exc:  # mensagem ao usuário; nada é aplicado
            self.signals.error.emit(str(exc) or exc.__class__.__name__); return
        if self._cancel.is_set():
            self.signals.cancelled.emit(); return
        self.signals.done.emit(result)


class ProcessJob(Job):
    """Mesma interface de Job, mas o motor roda em processo separado."""

    def __init__(self, module, func, args=(), kwargs=None):
        super().__init__(None, True)
        self.module = module; self.func = func; self.args = args; self.kwargs = kwargs or {}

    def run(self):
        import multiprocessing as mp
        import engines
        ctx = mp.get_context('spawn')
        recv, send = ctx.Pipe(duplex=False)
        proc = ctx.Process(target=engines.child, args=(send, self.module, self.func, self.args, self.kwargs), daemon=True)
        lost = 'O processo de cálculo terminou inesperadamente; nada foi alterado.'
        try:
            proc.start(); send.close()
            while True:
                if self._cancel.is_set():
                    proc.terminate(); proc.join(5); self.signals.cancelled.emit(); return
                if recv.poll(0.05):
                    try:
                        kind, value = recv.recv()
                    except EOFError:
                        self.signals.error.emit(lost); return
                    if kind == 'p':
                        self.signals.progress.emit(value)
                    elif kind == 'ok':
                        proc.join(5)
                        if self._cancel.is_set():
                            self.signals.cancelled.emit()
                        else:
                            self.signals.done.emit(value)
                        return
                    else:
                        proc.join(5); self.signals.error.emit(value); return
                elif not proc.is_alive() and not recv.poll():
                    self.signals.error.emit(lost); return
        except Exception as exc:
            if proc.is_alive():
                proc.terminate()
            self.signals.error.emit(str(exc))
        finally:
            recv.close()
