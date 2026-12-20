import qtawesome as qta
from PyQt6.QtCore import Qt, QTimer, pyqtSlot
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QTreeWidgetItem, QWidget
from ui_task_manager import Ui_TaskManager

from fmcllib.task import cancel_task, getall_task, remove_task


class TaskManager(QWidget, Ui_TaskManager):
    def __init__(self):
        super().__init__()
        self.setupUi(self)
        self.setWindowIcon(qta.icon("ei.tasks"))

        self.task_items: dict[int, QTreeWidgetItem] = {0: None}

        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.refresh)
        self.refresh_timer.start(1000)

    def refresh(self):
        exist_task_id = [0]
        for task in getall_task().values():
            exist_task_id.append(task["id"])
            if task["parent"] not in self.task_items:
                continue
            if task["id"] not in self.task_items:
                item = QTreeWidgetItem(self.task_items[task["parent"]])
                self.task_view.addTopLevelItem(item)
                self.task_items[task["id"]] = item
            else:
                item = self.task_items[task["id"]]
            for i, v in enumerate(
                [
                    str(task["id"]),
                    task["name"],
                    str(task["progress"]),
                    task["current_work"],
                    "" if task["error"] == None else task["error"][0],
                ]
            ):
                item.setText(i, v)
                item.setToolTip(i, v)
                if task["error"] != None:
                    item.setForeground(i, QColor("#c42b1c"))
                else:
                    item.setData(i, Qt.ItemDataRole.ForegroundRole, None)
        # 父任务的id一定比子任务的id大
        # 先移除子任务在移除父任务
        for task_id in reversed(sorted(self.task_items)):
            if task_id not in exist_task_id:
                item = self.task_items.pop(task_id)
                if item.parent() != None:
                    item.parent().removeChild(item)
                else:
                    self.task_view.takeTopLevelItem(
                        self.task_view.indexOfTopLevelItem(item)
                    )

    @pyqtSlot()
    def on_task_view_itemSelectionChanged(self):
        self.remove_err_task_button.setEnabled(len(self.task_view.selectedItems()) > 0)
        self.cancel_task_button.setEnabled(len(self.task_view.selectedItems()) > 0)

    @pyqtSlot(bool)
    def on_remove_err_task_button_clicked(self, _):
        items = self.task_view.selectedItems()
        for task_id, item in self.task_items.items():
            # 不等于None说明是错误任务
            if item in items and item.data(0, Qt.ItemDataRole.ForegroundRole) != None:
                remove_task(task_id)

    @pyqtSlot(bool)
    def on_cancel_task_button_clicked(self, _):
        items = self.task_view.selectedItems()
        for task_id, item in self.task_items.items():
            if item in items:
                cancel_task(task_id)
