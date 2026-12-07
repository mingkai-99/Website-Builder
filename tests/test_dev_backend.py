import multiprocessing

from scripts.dev_backend import LocalReload, stop_worker
from uvicorn import Config


def wait_forever(sockets=None):
    multiprocessing.Event().wait()


def test_stop_worker_terminates_a_worker_that_does_not_exit():
    worker = multiprocessing.get_context('spawn').Process(target=wait_forever)
    worker.start()
    try:
        stop_worker(worker)
        assert not worker.is_alive()
        assert worker.exitcode is not None
    finally:
        if worker.is_alive():
            worker.kill()
            worker.join(timeout=5)


def test_reload_replaces_the_previous_worker():
    reloader = LocalReload.__new__(LocalReload)
    reloader.config = Config('asgi:app')
    reloader.target = wait_forever
    reloader.sockets = []
    reloader.mtimes = {}
    reloader.process = multiprocessing.get_context('spawn').Process(target=wait_forever)
    previous = reloader.process
    previous.start()
    try:
        reloader.restart()
        assert not previous.is_alive()
        assert reloader.process.pid != previous.pid
        assert reloader.process.is_alive()
    finally:
        stop_worker(reloader.process)
