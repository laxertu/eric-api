"""
Threads for the work that waits for Redis, so that it doesn't stop the event loop.

Eric's repositories and queues are synchronous. Two executors, as they need different guarantees:

* **channels**: a single thread for everything that reads or changes which channels and listeners exist. One thing at a
  time, so it needs no locks, and broadcasts keep their order.
* **pushes**: some threads for messages to one listener, that touch only its queue.

The size of the second one suits a remote Redis: with 1 ms of latency, 8 threads attend 3 times the requests of 1. With a
local one, more threads are slightly slower.
"""
from concurrent.futures import ThreadPoolExecutor

channels_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='channels')
push_workers = ThreadPoolExecutor(max_workers=8, thread_name_prefix='push')
