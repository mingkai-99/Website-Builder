"""Local backend reloading without Windows console Ctrl+C broadcasts."""

import argparse
import logging
import os
from pathlib import Path

from uvicorn import Config, Server
from uvicorn._subprocess import get_subprocess
from uvicorn.supervisors.statreload import StatReload


def stop_worker(worker):
    if worker.is_alive():
        worker.terminate()
    worker.join(timeout=5)
    if worker.is_alive():
        worker.kill()
        worker.join(timeout=5)
    if worker.is_alive():
        raise RuntimeError('The previous backend worker could not be stopped')


class LocalReload(StatReload):
    def iter_py_files(self):
        # Watch application code, not virtualenvs, test runs or uploaded files.
        root = Path(__file__).resolve().parents[1]
        yield from root.glob('*.py')
        for directory in ('scripts', 'web'):
            yield from (root / directory).rglob('*.py')

    def restart(self):
        self.mtimes = {}
        stop_worker(self.process)
        self.process = get_subprocess(config=self.config, target=self.target, sockets=self.sockets)
        self.process.start()

    def shutdown(self):
        stop_worker(self.process)
        for sock in self.sockets:
            sock.close()
        logging.getLogger('uvicorn.error').info('Stopped local backend reloader')


def main():
    os.environ.setdefault('SITEGENIE_LOCAL_DEMO', '1')
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    config = Config('asgi:app', host='127.0.0.1', port=args.port, reload=True)
    server = Server(config)
    sock = config.bind_socket()
    LocalReload(config, target=server.run, sockets=[sock]).run()


if __name__ == '__main__':
    main()
