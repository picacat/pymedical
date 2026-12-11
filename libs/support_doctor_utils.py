"""支援醫師報備檢查 2026-12-11

登入者職稱為「支援醫師」時:
    1. 先查 support_doctor_report 是否有涵蓋今天的報備期間 → 有就直接放行
    2. 沒有 → 詢問是否已至「醫事人員及醫事機構線上申辦系統」報備
    3. 已報備 → 輸入報備支援期間並存檔
    4. 未報備 / 取消 / 輸入的期間不含今天 → 警告健保申報會遭到退件
"""

# -*- coding: utf-8 -*-

import datetime

from PyQt5 import QtCore, QtWidgets
from PyQt5.QtWidgets import QMessageBox, QPushButton

from libs import system_utils

TABLE_NAME = "support_doctor_report"


def ensure_table(database):
    """確保報備資料表存在 (比照 notification_utils.ensure_table)."""
    sql = f"""
        CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
            ReportKey INT NOT NULL AUTO_INCREMENT,
            Doctor VARCHAR(50) NOT NULL,
            StartDate DATE NOT NULL,
            EndDate DATE NOT NULL,
            CreatedAt DATETIME NOT NULL,
            PRIMARY KEY (ReportKey),
            KEY idx_doctor_date (Doctor, StartDate, EndDate)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
    """
    database.exec_sql(sql)


def get_report_period(database, doctor, check_date=None):
    """取得涵蓋 check_date 的報備期間, 沒有則回傳 None."""
    if check_date is None:
        check_date = datetime.date.today()

    doctor_str = str(doctor).replace("\\", "\\\\").replace('"', '\\"')
    date_str = check_date.strftime("%Y-%m-%d")
    sql = f"""
        SELECT StartDate, EndDate FROM {TABLE_NAME}
        WHERE
            Doctor = "{doctor_str}" AND
            StartDate <= "{date_str}" AND
            EndDate >= "{date_str}"
        ORDER BY EndDate DESC
        LIMIT 1
    """
    rows = database.select_record(sql)
    if len(rows) <= 0:
        return None

    return rows[0]["StartDate"], rows[0]["EndDate"]


def save_report_period(database, doctor, start_date, end_date):
    sql = f"""
        INSERT INTO {TABLE_NAME} (Doctor, StartDate, EndDate, CreatedAt)
        VALUES (%s, %s, %s, %s)
    """
    database.exec_sql(
        sql,
        (
            doctor,
            start_date.strftime("%Y-%m-%d"),
            end_date.strftime("%Y-%m-%d"),
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )


class DialogSupportPeriod(QtWidgets.QDialog):
    """輸入報備支援期間."""

    def __init__(self, parent, doctor):
        super().__init__(parent)
        self.setWindowTitle("報備支援期間")
        self.setMinimumWidth(420)

        today = QtCore.QDate.currentDate()

        label = QtWidgets.QLabel(
            f"<font size='4'><b>{doctor} 醫師</b>, 請輸入已報備的支援期間:</font>"
        )

        self.dateEdit_start = QtWidgets.QDateEdit(today)
        self.dateEdit_end = QtWidgets.QDateEdit(today)
        for date_edit in (self.dateEdit_start, self.dateEdit_end):
            date_edit.setCalendarPopup(True)
            date_edit.setDisplayFormat("yyyy 年 MM 月 dd 日")

        form = QtWidgets.QFormLayout()
        form.addRow("支援起日:", self.dateEdit_start)
        form.addRow("支援迄日:", self.dateEdit_end)

        button_box = QtWidgets.QDialogButtonBox()
        button_box.addButton("存檔", QtWidgets.QDialogButtonBox.AcceptRole)
        button_box.addButton("取消", QtWidgets.QDialogButtonBox.RejectRole)
        button_box.accepted.connect(self._accept)
        button_box.rejected.connect(self.reject)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(label)
        layout.addLayout(form)
        layout.addWidget(button_box)

    def _accept(self):
        if self.end_date() < self.start_date():
            system_utils.show_message_box(
                QMessageBox.Warning,
                "日期錯誤",
                '<font color="red"><h3>支援迄日不可早於支援起日!</h3></font>',
                "請重新輸入報備支援期間.",
            )
            return

        self.accept()

    def start_date(self):
        return self.dateEdit_start.date().toPyDate()

    def end_date(self):
        return self.dateEdit_end.date().toPyDate()


class DialogSupportReportList(QtWidgets.QDialog):
    """查看支援報備資料 (唯讀)."""

    HEADERS = ["醫師", "支援起日", "支援迄日", "登錄日期"]

    def __init__(self, parent, database):
        super().__init__(parent)
        self.database = database
        self.setWindowTitle("支援醫師報備查詢")
        self.resize(640, 480)

        self.tableWidget = QtWidgets.QTableWidget(0, len(self.HEADERS))
        self.tableWidget.setHorizontalHeaderLabels(self.HEADERS)
        self.tableWidget.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tableWidget.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.tableWidget.setAlternatingRowColors(True)
        self.tableWidget.verticalHeader().setVisible(False)
        self.tableWidget.horizontalHeader().setSectionResizeMode(
            QtWidgets.QHeaderView.Stretch
        )

        button_box = QtWidgets.QDialogButtonBox()
        button_box.addButton("關閉", QtWidgets.QDialogButtonBox.RejectRole)
        button_box.rejected.connect(self.reject)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.tableWidget)
        layout.addWidget(button_box)

        self._read_data()

    def _read_data(self):
        ensure_table(self.database)  # 從來沒有支援醫師登入過時, 表還不存在
        sql = f"""
            SELECT Doctor, StartDate, EndDate, CreatedAt FROM {TABLE_NAME}
            ORDER BY StartDate DESC, Doctor
        """
        rows = self.database.select_record(sql)

        self.tableWidget.setRowCount(len(rows))
        for row_no, row in enumerate(rows):
            values = [
                str(row["Doctor"]),
                _date_str(row["StartDate"]),
                _date_str(row["EndDate"]),
                _date_str(row["CreatedAt"], with_time=True),
            ]
            for col_no, value in enumerate(values):
                item = QtWidgets.QTableWidgetItem(value)
                item.setTextAlignment(QtCore.Qt.AlignCenter)
                self.tableWidget.setItem(row_no, col_no, item)


def _date_str(value, with_time=False):
    if value is None:
        return ""

    if with_time and isinstance(value, datetime.datetime):
        return value.strftime("%Y-%m-%d %H:%M")

    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.strftime("%Y-%m-%d")

    return str(value)


def open_support_report_list(parent, database):
    dialog = DialogSupportReportList(parent, database)
    dialog.exec_()
    dialog.deleteLater()


def _ask_reported(parent):
    msg_box = QMessageBox(parent)
    msg_box.setIcon(QMessageBox.Question)
    msg_box.setWindowTitle("支援醫師報備提醒")
    msg_box.setText(
        "<font size='4' color='blue'><b>"
        "您是否已向「醫事人員及醫事機構線上申辦系統」報備本院所的支援?"
        "</b></font>"
    )
    msg_box.setInformativeText("支援醫師須事先完成報備, 健保申報才會被受理.")
    msg_box.addButton(QPushButton("尚未報備"), QMessageBox.NoRole)  # 0
    msg_box.addButton(QPushButton("已報備"), QMessageBox.YesRole)  # 1

    return msg_box.exec_() == 1


def _warn_not_reported(reason):
    system_utils.show_message_box(
        QMessageBox.Critical,
        "支援醫師未報備",
        '<font size="5" color="red"><b>'
        "未完成支援報備, 本次看診的健保申報將會遭到退件!"
        "</b></font>",
        f"{reason}<br>請盡速至「醫事人員及醫事機構線上申辦系統」完成支援報備, "
        "報備完成後重新登入即可登錄報備期間.",
    )


def check_support_doctor_report(parent, database, doctor):
    """支援醫師登入時的報備檢查. 回傳 True 表示今天在報備期間內."""
    try:
        ensure_table(database)
        if get_report_period(database, doctor) is not None:
            return True
    except Exception as e:
        system_utils.loggin_error("system_errors.log", f"支援醫師報備查詢失敗: {e}")
        return True  # 查詢失敗不擋使用者登入

    if not _ask_reported(parent):
        _warn_not_reported("您尚未報備支援.")
        return False

    dialog = DialogSupportPeriod(parent, doctor)
    try:
        if dialog.exec_() != QtWidgets.QDialog.Accepted:
            _warn_not_reported("您未輸入報備支援期間.")
            return False

        start_date = dialog.start_date()
        end_date = dialog.end_date()
    finally:
        dialog.deleteLater()

    save_report_period(database, doctor, start_date, end_date)

    today = datetime.date.today()
    if not (start_date <= today <= end_date):
        _warn_not_reported(f"報備期間 {start_date} 至 {end_date} 不包含今天 ({today}).")
        return False

    return True
