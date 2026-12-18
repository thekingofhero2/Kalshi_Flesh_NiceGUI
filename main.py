# -*- coding: utf-8 -*-
"""Kalshi 账户管理系统 —— 程序入口。

开发运行：python main.py
打包运行：python build.py 产物
         Windows -> dist/KalshiDesk.exe
         macOS   -> dist/KalshiDesk.app
         Linux   -> dist/KalshiDesk
"""
from kalshi_desk.app import main

if __name__ in {"__main__", "__mp_main__"}:
    main()
