import os
from multiprocessing import Process

from redis import Redis
from rq import Queue, Worker


QUEUES = ["processamento_tarefa"]


def run_worker() -> None:
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    conn = Redis.from_url(redis_url)
    queues = [Queue(name, connection=conn) for name in QUEUES]
    worker = Worker(queues, connection=conn)
    worker.work()


if __name__ == "__main__":
    concurrency = int(os.getenv("WORKER_CONCURRENCY", "1"))
    if concurrency <= 1:
        run_worker()
    else:
        processes = [Process(target=run_worker) for _ in range(concurrency)]
        for process in processes:
            process.start()
        for process in processes:
            process.join()
