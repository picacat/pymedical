# -*- coding: UTF-8 -*-
import os
from datetime import datetime

from libs import system_utils


# 日誌檔 2019.12.25
def write_event_log(database, user_name, log_type, program_name, log):
    fields = ["UserName", "IP", "LogType", "ProgramName", "Log"]

    try:
        data = [user_name, system_utils.get_ip(), log_type, program_name, log]
        database.insert_record("event_log", fields, data)
    except Exception as e:
        message = (
            f"{datetime.now():%Y-%m-%d %H:%M:%S} {type(e).__name__}: {e}\n"
            f"  {user_name} / {log_type} / {program_name} / {log}\n"
        )
        print(f"⚠️ 寫入 event_log 失敗：{message}")
        try:
            os.makedirs("log", exist_ok=True)
            with open("log/event_log_error.log", "a", encoding="utf-8") as f:
                f.write(message)
        except Exception:
            pass


def write_system_log(database, log_type, log_name, log):
    fields = ["LogType", "LogName", "Log"]
    data = [log_type, log_name, log]

    database.insert_record("system_log", fields, data)
