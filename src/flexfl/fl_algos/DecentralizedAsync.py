import numpy as np
import time
import os

from flexfl.builtins.FederatedABC import FederatedABC
from flexfl.builtins.WorkerManager import WorkerManager
from flexfl.builtins.Logger import Logger

class Task:
    WORK = 0
    WORK_DONE = 1

class DecentralizedAsync(FederatedABC):

    def __init__(self, *, 
        local_epochs: int = 3,
        da_penalty: float = 0.3,
        **kwargs
    ):
        super().__init__(**kwargs)
        self.local_epochs = local_epochs
        self.penalty = da_penalty
        self.version = 0
        self.serial = 0
        self.tasks = {}
        self.delay = float(os.environ.get("RESULT_DELAY", "0"))
        self.iteration = 0
        self.working = set()


    def trace_assignment(self, node):
        assert node not in self.tasks
        self.serial += 1
        self.tasks[node] = (self.serial, self.version)
        Logger.log("assignment", task=self.serial, worker=node, sent=self.version)

    def setup(self):
        if self.is_master:
            self.ml.load_data("val")
            self.wm.on_worker_disconnect = self.on_worker_disconnect
        else:
            self.ml.load_data("train")
        self.wm.set_callbacks(
            (Task.WORK, self.on_work),
            (Task.WORK_DONE, self.on_work_done)
        )


    def get_worker_info(self) -> dict:
        return {}


    def master_loop(self):
        self.weights = self.ml.get_weights()
        self.wm.wait_for_workers(self.min_workers)
        print("Starting...")
        Logger.log(Logger.START)
        self.epoch_start = time.time()
        pool = self.wm.get_subpool(self.min_workers, self.subpool_fn)
        self.wm.send_n(
            workers = pool, 
            payload = self.weights,
            type_ = Task.WORK
        )
        for node in pool:
            self.trace_assignment(node)
        self.working = set(pool)
        self.wm.on_new_worker = lambda *_: self.send_work()
        self.run_loop()
        self.wm.wait_for(self.finished)
        self.wm.end()


    def handle_iteration(self):
        self.iteration += 1
        if self.iteration % self.min_workers != 0:
            return
        epoch = self.iteration // self.min_workers
        self.ml.set_weights(self.weights)
        self.validate(epoch, split="val", verbose=True)
        stop = self.early_stop() or epoch == self.epochs
        if stop:
            Logger.log(Logger.END)
            self.running = False
            

    def on_work(self, sender_id, weights):
        Logger.log(Logger.WORKING_START)
        self.ml.set_weights(weights)
        t0 = time.perf_counter()
        self.ml.train(self.local_epochs)
        Logger.log("local_train_time", seconds=time.perf_counter()-t0)
        new_weights = self.ml.get_weights()
        Logger.log(Logger.WORKING_END)
        if self.delay:
            time.sleep(self.delay)
        self.wm.send(
            node_id = WorkerManager.MASTER_ID, 
            payload = new_weights, 
            type_ = Task.WORK_DONE
        )


    def on_work_done(self, sender_id, worker_weights):
        task, sent = self.tasks.pop(sender_id)
        Logger.log("result_received", task=task, worker=sender_id, sent=sent, current=self.version)
        self.working.discard(sender_id)
        if not self.running:
            return
        self.weights = self.linear_interpolation(
            self.weights, worker_weights, self.penalty
        )
        before = self.version
        self.version += 1
        Logger.log("applied", task=task, worker=sender_id, sent=sent, before=before, after=self.version, lag=before-sent)
        self.send_work()
        self.handle_iteration()


    def send_work(self):
        avaliable_workers = set(self.wm.worker_info.keys()) - self.working
        avaliable_workers &= self.wm.c.nodes
        remaining = self.epochs * self.min_workers - self.version
        if (not self.running or remaining <= len(self.working)
                or len(self.working) >= self.min_workers or not avaliable_workers):
            return
        new_worker = self.round_robin_single(avaliable_workers)
        self.working.add(new_worker)
        self.wm.send(
            node_id = new_worker,
            payload = self.weights,
            type_ = Task.WORK
        )


        self.trace_assignment(new_worker)

    def on_worker_disconnect(self, worker_id):
        if worker_id not in self.working:
            return
        self.working.remove(worker_id)
        self.tasks.pop(worker_id, None)
        self.send_work()


    def linear_interpolation(self, a: np.ndarray, b: np.ndarray, factor: float) -> np.ndarray:
        return a + (b - a)*factor


    def subpool_fn(self, size, worker_info):
        return self.round_robin_pool(size, set(worker_info.keys()))
    

    def finished(self):
        return len(self.working) == 0
