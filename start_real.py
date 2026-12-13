# -*- coding: utf-8 -*-
"""真實資料模式啟動器：設 ALUMI_REAL=1 後開登入連接頁（由「登入連接_真實資料.bat」呼叫）。"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["ALUMI_REAL"] = "1"
target = os.path.join(HERE, "登入連接頁", "login_connector.py")
sys.argv = [target] + sys.argv[1:]
sys.path.insert(0, os.path.dirname(target))
os.chdir(os.path.dirname(target))
runpy.run_path(target, run_name="__main__")
