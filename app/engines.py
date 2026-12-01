"""Execução de motores pesados em processo separado (sem Qt).

Medição (ver dev/docs/DESEMPENHO.md, na pasta do projeto): com o motor numa thread, cada chamada que o
Qt faz ao Python precisa do GIL; com uma tarefa intensiva em paralelo, a
interface chegou a ficar ~7 s sem responder ao exibir uma tabela de 6.000
linhas. Em processo separado não há disputa de GIL. O custo fixo (iniciar o
processo e transferir os dados) só compensa em corpus grandes; por isso o
modo é escolhido pelo tamanho da entrada (PROCESS_THRESHOLD caracteres).
Cancelar encerra o processo filho: ele nunca altera o projeto.
"""
import importlib
import inspect
import time

PROCESS_THRESHOLD = 2_000_000


def accepts(fn, name):
    try:
        return name in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False


def resolve(module, func):
    return getattr(importlib.import_module(module), func)


def child(conn, module, func, args, kwargs):
    last = {'v': None, 't': 0.0}

    def progress(v):
        v = int(v); t = time.monotonic()
        if v != last['v'] and (t - last['t'] >= 0.1 or v >= 100):
            last['v'] = v; last['t'] = t
            conn.send(('p', v))
    try:
        kwargs = dict(kwargs)
        if '_numbers' in kwargs:  # opção do projeto "Considerar números como palavras", repassada ao processo filho
            from core import TOKEN_RE
            TOKEN_RE.set_numbers(kwargs.pop('_numbers'))
        fn = resolve(module, func)
        if accepts(fn, 'progress'):
            kwargs = dict(kwargs, progress=progress)
        conn.send(('ok', fn(*args, **kwargs)))
    except BaseException as exc:  # relatado ao processo principal
        conn.send(('err', str(exc) or exc.__class__.__name__))
    finally:
        conn.close()


def text_size(rows):
    return sum(len(str(r.get('Texto', ''))) for r in rows)
