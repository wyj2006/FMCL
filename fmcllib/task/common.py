import json
import threading
from traceback import format_exception
from typing import Literal, TypedDict

from result import Err, Ok, Result

from fmcllib.address import get_service_connection
from fmcllib.wrapper import safe_function

client = get_service_connection("task")
lock = threading.Lock()

ATTR_NAME = "name"
ATTR_PROGRESS = "progress"
ATTR_CURRENT_WORK = "current-work"
ATTR_ERROR = "error"


class TaskCancelled(Exception):
    pass


class Task:
    def __init__(self, name, parent_task_id=0):
        self.name = name
        self.parent_task_id = parent_task_id

    def __enter__(self):
        self.task_id = create_task(self.name, self.parent_task_id).unwrap_or(0)
        return self.task_id

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type == None:
            remove_task(self.task_id)
        elif exc_type == TaskCancelled:
            remove_task(self.task_id)
            return True
        else:
            modify_task(
                self.task_id,
                "error",
                (
                    str(exc_value),
                    "".join(format_exception(exc_type, exc_value, traceback)),
                ),
            )


class TaskDict(TypedDict):
    id: str
    name: str
    progress: float
    current_work: str
    parent: int
    children: list[int]


@safe_function(lock)
def create_task(name: str, parent_task_id=0) -> Result[int, str]:
    client.sendall(f'create "{name.replace('"','\\"')}" {parent_task_id}\0'.encode())
    result = json.loads(client.recv(1024 * 1024))
    if "error_msg" in result:
        return Err(result["error_msg"])
    return Ok(result["id"])


@safe_function(lock)
def remove_task(id: int) -> Result[None, str]:
    client.sendall(f"remove {id}\0".encode())
    result = json.loads(client.recv(1024 * 1024))
    if "error_msg" in result:
        return Err(result["error_msg"])
    return Ok(None)


@safe_function(lock)
def modify_task(
    id: int,
    attr_name: Literal["name", "progress", "current-work", "error"],
    value,
) -> Result[None, str]:
    if not isinstance(value, (tuple, list)):
        value = (value,)
    client.sendall(
        f'modify {id} {attr_name} {' '.join(map(lambda a:f'"{str(a).replace('"','\\"')}"',value))}\0'.encode()
    )
    result = json.loads(client.recv(1024 * 1024))
    if "error_msg" in result:
        if result["error_msg"] == "cancelled":
            raise TaskCancelled()
        return Err(result["error_msg"])
    return Ok(None)


def cancel_task(id: int):
    modify_task(id, "cancel", "true")


@safe_function(lock)
def getall_task() -> dict[str, TaskDict]:
    client.sendall(f"getall\0".encode())
    return json.loads(client.recv(2**30))


@safe_function(lock)
def get_task(id: int) -> Result[TaskDict, str]:
    client.sendall(f"get {id}\0".encode())
    result = json.loads(client.recv(1024 * 1024))
    if "error_msg" in result:
        return Err(result["error_msg"])
    return Ok(result)
