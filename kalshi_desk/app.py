# -*- coding: utf-8 -*-
"""Kalshi 账户管理系统（NiceGUI）。

启动：python -m kalshi_desk
浏览器打开 http://127.0.0.1:8090
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import socket
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from uuid import uuid4

from nicegui import app, context, events, run, ui
from kalshi_desk.i18n import t, get_lang, set_lang


def safe_notify(message, type: str = "info") -> None:
    """后台任务结束时的安全通知。

    页面切换/重建后原 slot 可能已删除，此时 ui.notify 会抛
    "The parent element this slot belongs to has been deleted."。
    这里先确认上下文仍有效，失效则静默丢弃。
    """
    try:
        slot = context.slot
        if slot is None or slot.parent is None:
            return
    except Exception:
        return
    try:
        ui.notify(message, type=type)
    except Exception:
        pass

from . import db, store, ws
from .api import ACTION_LABEL, ENV_LABEL, ENDPOINTS, DeskAPI

logger = logging.getLogger(__name__)

CSS = """
:root { --kd-bg:#07080b; --kd-panel:#0c0e13; --kd-line:#181c24;
        --kd-line-strong:#242a36; --kd-text:#e8ebf1; --kd-muted:#79808f;
        --kd-accent:#35e0a1;
        --kd-mono:"JetBrains Mono","Cascadia Mono","SFMono-Regular",Consolas,monospace; }
html, body { background: var(--kd-bg); }
body { color: var(--kd-text); font-size: 13.5px; letter-spacing: .005em;
       -webkit-font-smoothing: antialiased;
       font-family: "Inter","SF Pro Text","PingFang SC","Microsoft YaHei",sans-serif;
       background-image:
         radial-gradient(900px 420px at 16% -12%, rgba(53,224,161,.055), transparent 62%),
         linear-gradient(rgba(255,255,255,.017) 1px, transparent 1px),
         linear-gradient(90deg, rgba(255,255,255,.017) 1px, transparent 1px);
       background-size: auto, 44px 44px, 44px 44px;
       background-attachment: fixed; }
::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-thumb { background: #20242d; border-radius: 8px; }
::-webkit-scrollbar-track { background: transparent; }

.kd-shell { max-width: 1480px; margin: 0 auto; padding: 0 28px 64px; gap: 0; }
.kd-topbar { position: sticky; top: 0; z-index: 20; padding: 12px 0 13px;
             background: rgba(7,8,11,.88); backdrop-filter: blur(12px);
             border-bottom: 1px solid var(--kd-line); margin-bottom: 22px; }
.kd-wordmark { font-family: var(--kd-mono); font-size: 12px; font-weight: 700;
               letter-spacing: .26em; color: var(--kd-text); }
.kd-mut { color: var(--kd-muted); }
.kd-key { font-family: var(--kd-mono); font-size: 10.5px; color: var(--kd-muted);
          border: 1px solid var(--kd-line); border-radius: 4px; padding: 1px 6px; }

.kd-nav { width: 192px; flex-shrink: 0; position: sticky; top: 74px; gap: 1px;
          padding-top: 2px; }
.kd-nav-item { width: 100%; justify-content: flex-start; color: var(--kd-muted);
               border-radius: 6px; padding: 8px 12px; font-size: 12.5px;
               letter-spacing: .02em; position: relative; }
.kd-nav-item:hover { background: rgba(255,255,255,.04); color: var(--kd-text); }
.kd-nav-active { background: rgba(53,224,161,.075)!important;
                 color: var(--kd-accent)!important; }
.kd-nav-active::before { content: ""; position: absolute; left: -10px; top: 9px;
                         bottom: 9px; width: 2px; border-radius: 2px;
                         background: var(--kd-accent);
                         box-shadow: 0 0 12px rgba(53,224,161,.65); }
.kd-nav-sep { margin: 8px 4px; background: var(--kd-line); }
.kd-content { flex: 1; min-width: 0; gap: 20px; }

.kd-share-panel { width: 460px; max-width: 92vw; height: 100%; border-radius: 0;
                  background: #0d1424; padding: 18px; overflow-y: auto;
                  border-left: 1px solid var(--kd-line); }
.kd-share-canvas { width: 100%; height: auto; display: block;
                   border-radius: 12px; border: 1px solid var(--kd-line);
                   box-shadow: 0 12px 40px rgba(0,0,0,.45); }
.kd-share-btn { color: var(--kd-accent); }

.kd-donate-grid { display: flex; flex-wrap: nowrap; gap: 16px; align-items: stretch; }
.kd-donate-card { flex: 1 1 0; min-width: 0; gap: 10px; padding: 24px 20px;
                  border-radius: 14px; border: 1px solid var(--kd-line);
                  background: rgba(12,14,19,.72); transition: border-color .2s, transform .2s; }
.kd-donate-card:hover { border-color: rgba(53,224,161,.45); transform: translateY(-2px); }
.kd-donate-icon { font-size: 28px; color: var(--kd-accent); }
.kd-donate-name { font-size: 15px; font-weight: 700; letter-spacing: .05em; }
.kd-donate-desc { font-size: 12px; color: var(--kd-muted); line-height: 1.7; flex: 1; }
.kd-donate-go, .kd-donate-go:hover { display: inline-flex; align-items: center;
                justify-content: center; width: 100%; padding: 9px 14px;
                border-radius: 8px; text-decoration: none;
                background: rgba(53,224,161,.14); color: var(--kd-accent);
                border: 1px solid rgba(53,224,161,.35); font-size: 12.5px;
                font-weight: 600; transition: background .18s; }
.kd-donate-go:hover { background: rgba(53,224,161,.24); }
.kd-disclaimer { font-size: 12px; line-height: 1.7; color: #c9a76b;
                 padding-bottom: 14px; }
.kd-disclaimer .q-icon { color: #d9b06f; }
@media (max-width: 720px) { .kd-donate-grid { flex-wrap: wrap; }
                           .kd-donate-card { flex: 1 1 100%; } }

.kd-page-head { padding-bottom: 16px; border-bottom: 1px solid var(--kd-line); }
.kd-eyebrow { font-family: var(--kd-mono); font-size: 10px; letter-spacing: .24em;
              color: var(--kd-accent); opacity: .9; }
.kd-page-title { font-size: 21px; font-weight: 650; letter-spacing: -.015em;
                 line-height: 1.2; margin-top: 2px; }
.kd-page-desc { font-size: 12px; color: var(--kd-muted); }

.kd-metric-row { border-top: 1px solid var(--kd-line);
                 border-bottom: 1px solid var(--kd-line); }
.kd-metric { flex: 1; padding: 18px 20px; border-left: 1px solid var(--kd-line); }
.kd-metric:first-child { border-left: none; padding-left: 0; }
.kd-metric-label { font-family: var(--kd-mono); font-size: 10px; letter-spacing: .16em;
                   text-transform: uppercase; color: var(--kd-muted); }
.kd-metric-value { font-family: var(--kd-mono); font-size: 25px; font-weight: 600;
                   letter-spacing: -.02em; font-variant-numeric: tabular-nums;
                   margin-top: 8px; line-height: 1.1; }
.kd-metric-sub { font-family: var(--kd-mono); font-size: 10.5px; color: var(--kd-muted);
                 margin-top: 5px; }
.kd-section { font-family: var(--kd-mono); font-size: 10.5px; letter-spacing: .18em;
              text-transform: uppercase; color: var(--kd-muted);
              display: flex; align-items: center; gap: 8px; padding-top: 2px; }
.kd-section::before { content: ""; width: 3px; height: 10px; border-radius: 1px;
                      background: var(--kd-accent); display: inline-block; }

.q-table { background: transparent; }
.q-table thead tr { background: transparent; }
.q-table thead th { color: var(--kd-muted); font-family: var(--kd-mono);
                    font-size: 10px; letter-spacing: .12em; text-transform: uppercase;
                    border-bottom: 1px solid var(--kd-line-strong)!important;
                    padding: 10px 12px; }
.q-table tbody td { border-bottom: 1px solid rgba(255,255,255,.04)!important;
                    font-size: 12.5px; padding: 9px 12px; }
.q-table tbody tr:hover { background: rgba(53,224,161,.045)!important; cursor: pointer; }
.q-table td, .q-table th { font-variant-numeric: tabular-nums; }
.q-table td { font-family: var(--kd-mono); }

.q-tab { min-height: 38px; font-size: 12px; letter-spacing: .04em; padding: 0 14px; }
.q-tabs { border-bottom: 1px solid var(--kd-line); }
.q-tab--active { color: var(--kd-accent)!important; }
.q-tab__indicator { height: 1px!important; background: var(--kd-accent)!important; }

.q-field--outlined .q-field__control { border-radius: 6px;
                                      background: rgba(255,255,255,.018); }
.q-field--outlined .q-field__control:before { border-color: var(--kd-line-strong); }
.q-btn { border-radius: 6px; letter-spacing: .03em; }
.q-dialog .q-card, .kd-dialog { background: #0b0d12!important;
                                border: 1px solid var(--kd-line-strong);
                                border-radius: 10px!important; }
.q-notification { background: #11141a; border: 1px solid var(--kd-line-strong);
                  border-radius: 8px; font-size: 12.5px; }

.kd-pos { color: var(--kd-accent); }
.kd-neg { color: #ff6b7a; }
.kd-actions .q-btn__content { white-space: nowrap; }
.kd-auth { min-height: 100vh; display: flex; align-items: center; justify-content: center;
           padding: 24px; }
.kd-auth-inner { width: 372px; max-width: 94vw; padding: 30px 28px;
                 border: 1px solid var(--kd-line-strong); border-radius: 12px;
                 background: rgba(12,14,19,.82); backdrop-filter: blur(10px);
                 box-shadow: 0 30px 90px rgba(0,0,0,.45); }
.kd-fade { animation: kdFade .3s cubic-bezier(.22,.7,.3,1) both; }
@keyframes kdFade { from { opacity: 0; transform: translateY(7px); }
                    to { opacity: 1; transform: none; } }
"""

TAB_OVER, TAB_POS, TAB_ORD, TAB_FILL, TAB_WS, TAB_SUB, TAB_SET = (
    "概览", "持仓", "订单", "成交", "数据订阅", "子账户 / 分片", "设置")

PAGE_OVER, PAGE_TRADE, PAGE_ANALY, PAGE_SET, PAGE_DONATE = (
    "概览", "交易", "分析", "系统设置", "打赏")
PAGES = (PAGE_OVER, PAGE_TRADE, PAGE_ANALY, PAGE_SET)
PAGE_ICONS = {
    PAGE_OVER: "insights",
    PAGE_TRADE: "candlestick_chart",
    PAGE_ANALY: "query_stats",
    PAGE_SET: "settings",
    PAGE_DONATE: "volunteer_activism",
}
PAGE_META = {
    PAGE_OVER: ("ACCOUNT", "账户概览", "余额、敞口与子账户分片，读取本地最新快照"),
    PAGE_TRADE: ("EXECUTION", "交易", "持仓、订单、成交与子账户；手动下单按分类与周期筛选"),
    PAGE_ANALY: ("ANALYTICS", "分析", "近 30 天成交与已结算盈亏，"
                                   "以及单 ticker 成交量价格档 / 每秒分布"),
    PAGE_SET: ("CONTROL", "系统设置", "同步、连接、代理与用户权限"),
    PAGE_DONATE: ("SUPPORT", "打赏支持", "Kalshi Desk 完全免费，可选打赏支持后续开发"),
}

# 打赏档位：(名称, 图标, 说明, 链接)
DONATE_TIERS = (
    ("Supporter", "volunteer_activism", "一次性小额支持，为项目添一份力",
     "https://qiaojianpanda.gumroad.com/l/wjkjyz"),
    ("Patron", "favorite", "持续支持项目维护与版本更新",
     "https://qiaojianpanda.gumroad.com/l/yfmlo"),
    ("Sponsor", "workspace_premium", "深度赞助，助力新功能与新市场接入",
     "https://qiaojianpanda.gumroad.com/l/issobm"),
)

FREQ_ORDER = ["fifteen_min", "hourly", "daily", "weekly", "monthly",
              "quarterly", "annual", "one_off", "custom", "often", "irregular"]
FREQ_CN = {
    "fifteen_min": "15 分钟", "hourly": "每小时", "daily": "每日",
    "weekly": "每周", "monthly": "每月", "quarterly": "每季",
    "annual": "每年", "one_off": "一次性", "one_time": "一次性",
    "custom": "不定期", "often": "高频", "irregular": "不定期",
    "adhoc": "不定期",
}
CATEGORY_CN = {
    "Crypto": "加密货币", "Sports": "体育", "Politics": "政治",
    "Elections": "选举", "Economics": "经济", "Financials": "金融",
    "Companies": "公司", "Entertainment": "娱乐", "Culture": "文化",
    "World": "国际", "Climate and Weather": "气候天气", "Health": "健康",
    "Science and Technology": "科技", "Transportation": "交通",
    "Commodities": "大宗商品", "Mentions": "提及次数", "Social": "社会",
    "AI": "人工智能", "Business": "商业", "Education": "教育",
    "Exotics": "另类", "other": "其他", "Other": "其他",
}
TZ_OPTIONS = {
    "Asia/Shanghai": "北京时间",
    "UTC": "UTC",
    "America/New_York": "美东",
}
# 实时成交图叠加均线：(key, 周期, 颜色)；默认显示集合（默认开 ma3/ma10/ma30，ma60 关）
TRADE_CHART_MAS = (
    ("ma3", 3, "#ffb74d"),
    ("ma10", 10, "#ba68c8"),
    ("ma30", 30, "#64b5f6"),
    ("ma60", 60, "#f06292"),
)
TRADE_CHART_MA_DEFAULT = ("ma3", "ma10", "ma30")


def usd(x: Optional[float], signed: bool = False) -> str:
    if x is None:
        return "—"
    body = f"${abs(x):,.2f}"
    if x < 0:
        return f"-{body}"
    return f"+{body}" if signed and x > 0 else body


def perps_price(x: Optional[float]) -> str:
    """Perps 价格保留 4 位小数（tick_size 常见为 0.0001）。"""
    return f"${x:,.4f}" if x is not None else "—"


# CF index → (perps ticker, 合约对应 BTC 数量换算倍数)
# KXBTCPERP 每张 = 0.0001 BTC，价格 × 10000 = BTC/USD
CF_PERPS_MAP = {"BRTI": ("KXBTCPERP", 10000.0)}


# ================= 市场白名单 =================
# 只保留这些系列（series ticker），其他品类与周期的市场全部隐藏。
# 要放开更多市场，把对应系列 ticker 加进集合即可，比如 {"KXBTC15M", "KXETH15M"}。
ALLOWED_SERIES = {"KXBTC15M"}


def _allowed_series(series: dict) -> bool:
    """catalog 条目过滤：category 非空、非测试、且 ticker 在白名单内。"""
    ticker = (series.get("ticker") or "").strip().upper()
    return bool(series.get("category")) \
        and "test" not in series["category"].lower() \
        and ticker in ALLOWED_SERIES


def fmt_ts(v) -> str:
    if v is None or v == "":
        return "—"
    try:
        if isinstance(v, (int, float)):
            t = float(v)
            if t > 2e10:
                t /= 1000.0
            return datetime.fromtimestamp(t).strftime("%m-%d %H:%M:%S")
        s = str(v)
        if s.isdigit():          # 库里 created_ts 存成 VARCHAR 的秒级时间戳
            return fmt_ts(int(s))
        s = s.replace("Z", "+00:00")
        return datetime.fromisoformat(s).astimezone().strftime("%m-%d %H:%M:%S")
    except (ValueError, OSError, OverflowError):
        return str(v)[:19]


def fmt_dt(v, fmt: str = "%m-%d %H:%M:%S") -> str:
    """格式化已是 datetime 的值（DuckDB 视图返回的三时区列），带兜底。"""
    if v is None or v == "":
        return "—"
    if isinstance(v, datetime):
        return v.strftime(fmt)
    return fmt_ts(v)


def _fmt_elapsed(secs) -> str:
    """秒数 → HH:MM:SS。"""
    try:
        total = int(float(secs or 0))
    except (TypeError, ValueError):
        total = 0
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def _num(v) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None



class DeskUI:
    def __init__(self):
        self.authed = False
        self._restoring = False       # 持久登录后正在自动恢复 Kalshi 会话
        self.current_user: Optional[dict] = None
        self.page = PAGE_OVER
        self.user = ""
        self.api: Optional[DeskAPI] = None
        self.sess: Optional[dict] = None
        self.auto = True
        self.busy = False
        self.cooldown = 0.0  # 429 限流后的自动刷新恢复时间点
        self._trade_opening = False  # open_trade 重入保护：防多开交易对话框
        self._ws_panel_busy = False
        self._ws_total = 0            # 库内累计成交条数缓存（全表 COUNT 很贵，低频刷新）
        self._ws_total_ts = 0.0
        self._perps_panel_busy = False
        self._trade_chart_busy = False
        self._trade_chart_ticker = ""
        self._trade_chart_timer = None
        self._ma_visible = set(TRADE_CHART_MA_DEFAULT)   # 实时成交图叠加均线显示开关
        self._trade_chart_last_rows: list = []            # 最近一次秒聚合成交（切均线免重查库）
        self._trade_chart_last_open: Optional[float] = None
        self._trade_chart_last_close: Optional[float] = None
        # 逐笔成交驱动的实时价格刷新（WS 回调 → 合并后后台线程取盘口）
        self._trade_tick_cb = None
        self._trade_tick_pending = False
        self._trade_book_task = None
        self._quote: Optional[dict] = None   # 下单框当前 ticker 的行情快照
        # REST 行情节流：2 秒一次的成交图刷新不能每次都回源 /markets/{ticker}
        self._quote_cache_ticker = ""
        self._quote_cache_ts = 0.0
        self._page_timers: list = []         # 页面级定时器，重建页面时统一停掉
        self._cf_quote_timer = None   # 下单框 CF 面板实时刷新计时器
        # 下单框 BRTI 15 分钟 K 线（与 KXBTC15M 结算窗口对齐）
        self._brti_timer = None
        self._brti_busy = False
        self._brti_candles: list = []   # 已聚合好的 15 分钟 OHLC（来自 DuckDB）
        self._brti_last_fetch = 0.0     # 上次从库里取 tick 的时间戳
        self._brti_bucket: Optional[int] = None  # 上次聚合覆盖到的 15 分钟桶起点(ms)
        self._catalog = []           # 市场目录（series）内存缓存，跨多次下单复用
        self._catalog_env: Optional[str] = None   # 上面这份缓存属于哪个环境
        # CF Benchmarks 刷新状态
        self._cf_index_ids: set[str] = set()   # 当前活跃的 CF indexId 集合（动态发现）
        self._cf_last_discovery: float = 0.0    # 上次扫描 active 市场的时间戳
        self._cf_fail_until: float = 0.0        # 转发层不可用时的熔断截止时间
        self._cf_last_fetch: float = 0.0        # 上次成功回源 CF 的时间戳（60s tick 里限频）
        self._cf_last_error: str = ""           # 最近一次 CF 拉取失败原因（UI 展示）
        self.cfb_latest: dict[str, dict] = {}    # 最新 CF 快照缓存（UI 渲染用）
        self._cf_live_seq = -1                   # WS 消息计数，变化时才重绘
        self.ticks = 0
        self.status_filter: Optional[str] = "resting"
        self.orders_ticker = ""
        self.fills_ticker = ""
        self.fills_days: Optional[int] = 3
        # 订单/成交查询防重入（防抖）
        self._orders_busy = False
        self._orders_lock = asyncio.Lock()   # 订单刷新串行化，切换时排队而非丢弃
        self._orders_pending = 0             # 排队中的刷新数，归零才关 loading
        self._fills_busy = False
        self._pos_busy = False
        self._pem_text: Optional[str] = None
        self.proxy_cfg: dict = store.load_config()["proxy"]
        self.refresh_interval: int = store.load_config()["refresh_interval"]
        self.timer = None
        self.state = {"balance": {}, "positions": [], "orders": [], "fills": [], "subs": []}
        self.pos_by_ticker: dict = {}
        self.order_by_id: dict = {}
        # ticker → 最近买入单 client_order_id（持仓表 cid 列）。
        # 只在后台线程查询并缓存，绝不能在 UI 线程上直接读库。
        self._cid_map: dict = {}

    # ================= 页面骨架 =================
    def start(self) -> None:
        ui.dark_mode(True)
        ui.colors(primary="#3ee0a0", positive="#3ee0a0", negative="#ff6b7a",
                  info="#8b93a3")
        ui.add_css(CSS)
        self._mount_share_assets()
        self.trade_dlg = ui.dialog().props("persistent")
        self.trade_dlg.on_value_change(self._on_trade_dialog_change)
        self.order_dlg = ui.dialog().props("persistent")
        with ui.column().classes("kd-shell w-full") as self.root:
            pass

        # 登录态持久化：刷新页面后用 app.storage.user 恢复，不再回登录页
        saved_user = None
        try:
            saved_user = app.storage.user.get("kd_user")
        except Exception:
            saved_user = None
        user = store.find_user(saved_user) if saved_user else None
        if user:
            self.authed = True
            self.user = user["username"]
            self.current_user = user
            self._restoring = True
            asyncio.create_task(self._restore_login())

        self.rebuild()
        self.timer = ui.timer(self.refresh_interval, self.tick)
        # 首页必须先交付；DuckDB 锁等待/迁移不能阻塞 NiceGUI 的 3 秒响应窗口。
        asyncio.create_task(self._init_database())

    async def _init_database(self) -> None:
        try:
            await run.io_bound(db.init)
        except Exception as ex:
            self.notify(t('本地数据库无法打开（可能已被另一实例占用）：{v0}', v0=ex), type="negative")

    def _new_api(self, key_id: str, pem_path: str, env: str) -> DeskAPI:
        """按当前代理配置构造 API 客户端。"""
        return DeskAPI(key_id, pem_path, env, proxy=store.proxy_url(self.proxy_cfg))

    def rebuild(self) -> None:
        if not self._alive("root"):
            return
        # 停掉上一轮页面建的轮询定时器：否则每切一次页就多一个 2 秒定时器，
        # 越用越多，本地库查询和 UI 重绘会成倍叠加。
        for timer in self._page_timers:
            try:
                timer.active = False
            except Exception:
                pass
        self._page_timers = []
        self.root.clear()
        with self.root:
            if not self.authed:
                self.build_auth_login()
            elif self._restoring:
                with ui.column().classes("kd-auth w-full"):
                    with ui.column().classes("kd-auth-inner gap-3 kd-fade items-center"):
                        ui.spinner(size="lg")
                        ui.label(t('正在恢复登录会话…')).classes("text-sm kd-mut")
            elif self.api is None and self.is_admin:
                self.build_login()
            else:
                self.build_main()

    def _page_timer(self, interval: float, cb) -> ui.timer:
        """页面级定时器：登记后由 rebuild() 统一回收。"""
        timer = ui.timer(interval, cb)
        self._page_timers.append(timer)
        return timer

    def _alive(self, *names: str) -> bool:
        """检查页面容器是否仍然存在（后台任务返回后 UI 可能已被重建）。"""
        for name in names:
            el = getattr(self, name, None)
            if el is None:
                return False
            try:
                if el.is_deleted:
                    return False
            except Exception:
                return False
        return True

    def _el(self, name: str):
        """安全访问 UI 元素：属性不存在或已被 rebuild/clear 销毁则返回 None。"""
        el = getattr(self, name, None)
        if el is None:
            return None
        try:
            return None if el.is_deleted else el
        except Exception:
            return None

    # ================= 工作台登录 =================
    def build_auth_login(self) -> None:
        with ui.column().classes("kd-auth w-full"):
            with ui.column().classes("kd-auth-inner gap-4 kd-fade"):
                ui.label("KALSHI DESK").classes("kd-wordmark text-left w-full")
                with ui.column().classes("gap-1"):
                    ui.label(t('登录工作台')).classes("text-3xl font-semibold tracking-tight")
                    ui.label(t('本地账户，凭据只保存在本机 data/config.json。')) \
                        .classes("text-sm kd-mut")
                self.au_user = ui.input(t('用户名')).classes("w-full") \
                    .props("dense outlined autofocus")
                self.au_pass = ui.input(t('密码'), password=True, password_toggle_button=True) \
                    .classes("w-full").props("dense outlined")
                ui.button(t('登录'), on_click=self.do_auth_login) \
                    .props("unelevated color=primary").classes("w-full")
                ui.label(t('默认账户 admin / admin，可在「系统设置 → 用户管理」中新增或改密。')) \
                    .classes("text-xs kd-mut")
        self.au_pass.on("keydown.enter", self.do_auth_login)

    async def do_auth_login(self) -> None:
        username = (self.au_user.value or "").strip()
        user = store.check_login(username, self.au_pass.value or "")
        if not user:
            safe_notify(t('用户名或密码错误'), type="negative")
            return
        self.authed, self.user, self.current_user = True, username, user
        self.page = PAGE_OVER
        self._pem_text = None
        self._restoring = False
        try:
            app.storage.user["kd_user"] = username
        except Exception:
            pass
        safe_notify(t('欢迎，{v0}（{v1}）', v0=username, v1=self.role_label), type="positive")
        await self.auto_connect()
        self.rebuild()

    async def _restore_login(self) -> None:
        """刷新页面后的静默恢复：自动连接已保存的生产会话。"""
        try:
            await self.auto_connect()
        finally:
            self._restoring = False
            self.rebuild()

    async def auto_connect(self) -> None:
        """登录/刷新后尝试用本机已保存的 Kalshi 生产私钥自动连接。"""
        sess = store.load_session("prod")
        if not sess:
            return
        try:
            api = self._new_api(sess["key_id"], sess["pem_path"], sess["env"])
            bal = await run.io_bound(api.balance)
            await run.io_bound(db.save_balance, sess["env"], sess["key_id"], bal)
            self.api, self.sess = api, sess
        except Exception as ex:
            self.login_error = t('自动连接 Kalshi 失败：{v0}', v0=ex)

    # ================= 登录 =================
    def build_login(self) -> None:
        with ui.column().classes("kd-auth w-full"):
            with ui.column().classes("kd-auth-inner gap-4 kd-fade"):
                ui.label("KALSHI DESK").classes("kd-wordmark text-left w-full")
                with ui.column().classes("gap-1"):
                    ui.label(t('连接 Kalshi 账户')).classes("text-3xl font-semibold tracking-tight")
                    ui.label(t('上传 API 私钥后可同步余额、持仓、订单与成交，并直接下单。')) \
                        .classes("text-sm kd-mut")
                if getattr(self, "login_error", ""):
                    ui.label(self.login_error).classes("text-red-400 text-sm")
                saved_login = store.load_session("prod")
                has_saved = bool(saved_login and Path(saved_login["pem_path"]).exists())
                self.pem_name = ui.label(
                    t('已保存私钥，可直接连接（无需重新上传）') if has_saved
                    else t('未选择文件')).classes("text-xs kd-mut")
                ui.upload(label=t('上传 PEM 私钥（已保存过可跳过）'),
                          auto_upload=True, max_file_size=2_000_000,
                          on_upload=self.on_pem_upload).props("accept=.pem,.key,.txt flat bordered")
                self.key_input = ui.input(
                    "API Key ID", value=(saved_login or {}).get("key_id") or "",
                    placeholder=t('Kalshi 控制台创建 API Key 时生成的 Key ID')
                ).classes("w-full").props("dense outlined")
                ui.label(t('连接环境：生产环境')).classes("text-xs kd-mut")
                with ui.row().classes("w-full items-center gap-2"):
                    ui.button(t('连接账户'), icon="login", on_click=self.do_login) \
                        .props("unelevated color=primary").classes("flex-1")
                    ui.button(t('诊断 Key'), icon="troubleshoot", on_click=self.diagnose_key) \
                        .props("outline dense")
                self.diag_label = ui.label("").classes("text-xs kd-mut whitespace-pre-line")
                with ui.expansion(t('网络代理设置（SOCKS5）'), icon="lan") \
                        .classes("w-full text-sm"):
                    self.build_proxy_box()
                ui.separator()
                ui.label(t('私钥仅保存在本机 {v0}，不会发送到任何第三方服务。', v0=store.DATA_DIR)) \
                    .classes("text-xs kd-mut")

    async def on_pem_upload(self, e: events.UploadEventArguments) -> None:
        data = await e.file.read()
        try:
            text = store.normalize_pem(data)
        except Exception as ex:
            safe_notify(t('PEM 解析失败：{v0}', v0=ex), type="negative")
            return
        self._pem_text = text
        if el := self._el("pem_name"):
            el.set_text(t('已选择：{v0}', v0=e.file.name))
        safe_notify(t('私钥已载入'), type="positive")

    async def do_login(self) -> None:
        key_id = (self.key_input.value or "").strip()
        env = "prod"
        pem_text = self._pem_text
        if not pem_text:
            # 允许直接复用本机已保存的私钥，不需要每次重新上传
            saved = store.load_session(env)
            if saved:
                try:
                    pem_text = Path(saved["pem_path"]).read_text(encoding="utf-8")
                except OSError:
                    pem_text = None
                key_id = key_id or saved.get("key_id", "")
        await self._connect(key_id, env, pem_text)

    async def diagnose_key(self) -> None:
        """用当前 Key 请求生产余额，验证私钥与 Key ID 是否匹配。"""
        key_id = (self.key_input.value or "").strip()
        if not self._pem_text:
            safe_notify(t('请先上传 .pem 私钥文件'), type="warning")
            return
        if not key_id:
            safe_notify(t('请填写 API Key ID'), type="warning")
            return
        if el := self._el("diag_label"):
            el.set_text(t('诊断中…'))
        try:
            staged = store.stage_pem(self._pem_text)
        except Exception as ex:
            if el := self._el("diag_label"):
                el.set_text(t('私钥不可用：{v0}', v0=ex))
            return
        lines = []
        try:
            try:
                api = self._new_api(key_id, str(staged), "prod")
                bal = await run.io_bound(api.balance)
                lines.append(t('{v0}：认证通过，可用余额 {v1}', v0=t(ENV_LABEL['prod']), v1=usd(bal.get('available'))))
            except Exception as ex:
                msg = str(ex)
                if " 401" in msg or "401:" in msg:
                    msg = t('认证失败（401，Key 与私钥不匹配）')
                lines.append(f"{t(ENV_LABEL['prod'])}: {msg[:160]}")
        finally:
            try:
                staged.unlink()
            except OSError:
                pass
        if el := self._el("diag_label"):
            el.set_text("\n".join(lines))

    async def _connect(self, key_id: str, env: str,
                       pem_text: Optional[str] = None) -> None:
        key_id = (key_id or "").strip()
        pem_text = pem_text if pem_text is not None else self._pem_text
        if not pem_text:
            safe_notify(t('请先上传 .pem 私钥文件'), type="warning")
            return
        if not key_id:
            safe_notify(t('请填写 API Key ID（Kalshi 控制台创建 Key 时生成的 UUID）'),
                      type="warning")
            return
        staged = None
        try:
            staged = store.stage_pem(pem_text)
            api = self._new_api(key_id, str(staged), env)
            bal = await run.io_bound(api.balance)
            await run.io_bound(db.save_balance, env, key_id, bal)
            sess = store.save_session(key_id, pem_text, env)
            api = self._new_api(key_id, sess["pem_path"], env)
        except Exception as ex:
            safe_notify(t('连接失败：{v0}', v0=ex), type="negative")
            return
        finally:
            if staged is not None:
                try:
                    staged.unlink()
                except OSError:
                    pass
        self.api, self.sess = api, sess
        self.login_error = ""
        self._pem_text = None
        safe_notify(t('已连接 Kalshi 账户'), type="positive")
        self.rebuild()

    # ================= 主界面 =================
    def build_main(self) -> None:
        with ui.row().classes("kd-topbar w-full items-center gap-3"):
            ui.label("KALSHI DESK").classes("kd-wordmark")
            ui.badge(t(ENV_LABEL.get("prod", "生产"))).props("color=negative flat")
            if self.api and self.sess:
                ui.label(store.mask_key(self.sess["key_id"])).classes("kd-key")
            ui.space()
            if self.api:
                ui.switch(t('自动刷新'), value=self.auto,
                          on_change=lambda e: setattr(self, "auto", bool(e.value)))
                self.interval_label = ui.label(t('每 {v0} 秒', v0=self.refresh_interval)) \
                    .classes("text-xs kd-mut")
                ui.button(t('刷新'), icon="refresh",
                          on_click=lambda: self.refresh_all(manual=True)).props("flat dense")
            self.updated_label = ui.label(t('本地快照')).classes("text-xs kd-mut")
            ui.button(t('分享'), icon="ios_share",
                      on_click=self.open_share).props("flat dense") \
                .classes("kd-share-btn").tooltip(t('分享绩效卡片'))
            ui.button(icon="logout", on_click=self.do_logout) \
                .props("flat round dense") \
                .tooltip(t('退出（{v0} · {v1}）', v0=self.user, v1=self.role_label))

        with ui.row().classes("kd-disclaimer w-full items-center gap-2 no-wrap"):
            ui.icon("gpp_maybe").classes("text-base")
            ui.label(t('免责声明：Kalshi Desk 仅为本地交易工具，不构成任何投资建议；'
                       '交易产生的盈亏与风险由使用者自行承担。'))

        with ui.row().classes("w-full no-wrap items-start gap-6"):
            self.build_sidebar()
            self.body = ui.column().classes("kd-content")
        self.build_share_drawer()
        self.show_page(self.page)
        if self.api:
            asyncio.create_task(self.load_cached())
            asyncio.create_task(self._preload_catalog())   # 后台预热市场目录

    async def _preload_catalog(self) -> None:
        """后台预加载市场目录到内存，避免点「手动交易」时才同步拉取。"""
        if not self.api:
            return
        if self._catalog and self._catalog_env == self.api.env:
            return
        try:
            catalog = await run.io_bound(db.series_catalog, self.api.env)
            if not catalog:
                catalog = await run.io_bound(self.api.series_catalog)
                await run.io_bound(db.save_series_catalog, self.api.env, catalog)
            self._catalog = [s for s in catalog if _allowed_series(s)]
            self._catalog_env = self.api.env
        except Exception:
            pass   # 预热失败不影响后续手动交易时重新加载

    @property
    def is_admin(self) -> bool:
        return bool(self.current_user and self.current_user.get("role") == "admin")

    @property
    def role_label(self) -> str:
        return t('管理员') if self.is_admin else t('只读')

    def allowed_pages(self) -> list:
        base = list(PAGES) if self.is_admin else [PAGE_OVER]
        return base + [PAGE_DONATE]

    def build_sidebar(self) -> None:
        with ui.column().classes("kd-nav"):
            self.nav_buttons = {}
            for name in self.allowed_pages():
                if name == PAGE_DONATE:
                    ui.separator().classes("kd-nav-sep")
                btn = ui.button(t(name), icon=PAGE_ICONS[name],
                                on_click=lambda n=name: self.show_page(n)) \
                    .props("flat no-caps align=left").classes("kd-nav-item")
                self.nav_buttons[name] = btn
            ui.space()
            ui.label(f"{self.user}\n{self.role_label}").classes("text-xs kd-mut px-3")

    # ================= 打赏 =================
    def build_donate(self) -> None:
        with ui.column().classes("w-full gap-4 kd-fade"):
            with ui.row().classes("kd-donate-grid w-full"):
                for name, icon, desc, url in DONATE_TIERS:
                    with ui.column().classes("kd-donate-card"):
                        ui.icon(icon).classes("kd-donate-icon")
                        ui.label(name).classes("kd-donate-name")
                        ui.label(t(desc)).classes("kd-donate-desc")
                        with ui.link(target=url, new_tab=True).classes("kd-donate-go"):
                            with ui.row().classes("items-center gap-1 no-wrap"):
                                ui.label(t('前往打赏'))
                                ui.icon("open_in_new").classes("text-sm")
            ui.label(t('打赏完全自愿，不附带任何功能、数据或权限上的差异。')) \
                .classes("text-xs kd-mut")

    # ================= 分享侧边栏 =================
    def _mount_share_assets(self) -> None:
        """挂载分享卡片脚本（本地静态文件，打包后同样可用）。"""
        import sys
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
        static_dir = base / "kalshi_desk" / "static"
        if not static_dir.exists():
            static_dir = Path(__file__).resolve().parent / "static"
        if static_dir.exists():
            app.add_static_files("/kd-static", str(static_dir))
            ui.add_head_html('<script src="/kd-static/share.js"></script>')

    @staticmethod
    def _share_labels() -> dict:
        """卡片内文案随界面语言切换。"""
        return {
            "tagline": t('交易绩效快照'),
            "range": t('近 {d} 天'),
            "net": t('净盈亏'),
            "realized": t('已实现'),
            "unrealized": t('浮动'),
            "settled": t('已结算 {n} 个市场'),
            "winRate": t('胜率'),
            "grossProfit": t('总盈利'),
            "grossLoss": t('总亏损'),
            "profitFactor": t('盈亏比'),
            "volume": t('成交额'),
            "trades": t('成交笔数'),
            "contracts": t('合约数'),
            "fees": t('手续费'),
            "balance": t('可用余额'),
            "positions": t('持仓数'),
            "best": t('最佳'),
            "worst": t('最差'),
            "watermark": t('分享自 Kalshi Desk'),
            "tweet": t('Kalshi 绩效：近 {d} 天净盈亏 {net}，胜率 {wr}%。'),
        }

    def build_share_drawer(self) -> None:
        # 用右侧全高 dialog 实现侧边栏：right_drawer 属顶层布局元素，
        # 无法嵌在 self.root（Column）里，dialog 则没有这个限制。
        self.share_drawer = ui.dialog().props("position=right full-height")
        with self.share_drawer, ui.card().classes("kd-share-panel"):
            with ui.column().classes("w-full gap-2"):
                with ui.row().classes("w-full items-center"):
                    ui.icon("ios_share").classes("text-primary")
                    ui.label(t('分享绩效')).classes("kd-section")
                    ui.space()
                    ui.button(icon="close", on_click=self.share_drawer.close) \
                        .props("flat round dense")
                self.share_range = ui.toggle(
                    {7: "7D", 30: "30D", 90: "90D", 365: "1Y"}, value=30,
                    on_change=lambda e: asyncio.create_task(self._render_share(e.value)),
                ).props("dense no-caps spread").classes("w-full")
                ui.html('<canvas id="kd-share-canvas" class="kd-share-canvas"></canvas>',
                        sanitize=False)
                self.share_hint = ui.label("").classes("text-xs kd-mut")
                with ui.row().classes("w-full gap-2 no-wrap"):
                    ui.button(t('复制图片'), icon="content_copy",
                              on_click=self.copy_share_image) \
                        .props("unelevated dense no-caps").classes("flex-1")
                    ui.button(t('下载图片'), icon="download",
                              on_click=lambda: ui.run_javascript("KDShare.download()")) \
                        .props("outline dense no-caps").classes("flex-1")
                with ui.row().classes("w-full gap-2 no-wrap"):
                    ui.button(t('分享到 X'), icon="tag",
                              on_click=lambda: self._post_share("x")) \
                        .props("unelevated dense no-caps color=dark").classes("flex-1")
                    ui.button(t('分享到 Reddit'), icon="forum",
                              on_click=lambda: self._post_share("reddit")) \
                        .props("unelevated dense no-caps color=deep-orange").classes("flex-1")
                ui.label(t('分享时优先调起系统分享面板直接发送图片；系统不支持时回退为'
                           '复制图片并打开平台发帖页，在编辑框 Ctrl+V 粘贴即可。')) \
                    .classes("text-xs kd-mut")

    def open_share(self) -> None:
        if not self.api:
            safe_notify(t('请先连接账户'), type="warning")
            return
        self.share_drawer.open()
        asyncio.create_task(self._render_share(self.share_range.value))

    async def _sync_share_data(self, days: int = 30) -> None:
        """分享前拉一次最新余额/持仓/结算，保证卡片是按当前市价算的。"""
        if not self.api:
            return
        env = self.api.env
        key_id = (self.sess or {}).get("key_id") or ""

        async def step(fn, *args):
            try:
                return await run.io_bound(fn, *args)
            except Exception:
                return None

        # 结算接口单页只有 200 条：只取一页会让 30D/90D/1Y 看到同一批记录，
        # 各周期数字完全相同。本地历史没覆盖到窗口起点时按 cursor 翻页补齐，
        # 补齐后每次只需再拉一页新增。
        cutoff_ts = datetime.now().timestamp() - days * 86400
        oldest = await run.io_bound(db.oldest_settled_epoch, env)
        deep = oldest is None or oldest > cutoff_ts
        settle_args = ((None, 200, 12000, cutoff_ts) if deep else (None, 200))
        bal, pos, settles = await asyncio.gather(
            step(self.api.balance),
            step(self.api.positions),
            step(self.api.settlements, *settle_args),
        )
        if bal:
            await run.io_bound(db.save_balance, env, key_id, bal)
        if pos is not None:
            await run.io_bound(db.save_positions, env, pos)
        if settles:
            await run.io_bound(db.save_settlements, env, settles)

    async def _render_share(self, days: Optional[int] = None) -> None:
        if not self.api:
            return
        days = int(days or 30)
        self.share_range.value = days
        if self._alive("share_hint"):
            self.share_hint.set_text(t('正在同步最新行情并生成…'))
        await self._sync_share_data(days)
        stats = await run.io_bound(db.share_stats, self.api.env, days)
        payload = json.dumps({"stats": stats, "labels": self._share_labels()},
                             ensure_ascii=False)
        # dialog 内容挂载到 DOM 需要一拍，渲染失败时重试两次
        code = ("window.__kdShare = " + payload + ";"
                "try { return String(KDShare.render(window.__kdShare.stats, "
                "window.__kdShare.labels)); }"
                " catch (e) { return 'ERR:' + (e && e.stack || e); }")
        for _ in range(3):
            try:
                # create_task 不继承 slot 栈，必须显式进入容器才能定位客户端
                with self.share_drawer:
                    ok = await ui.run_javascript(code, timeout=10.0)
            except Exception as exc:
                ok = f"EXC:{exc}"
            if ok == "true":
                break
            logging.getLogger(__name__).warning("share render: %s", ok)
            await asyncio.sleep(0.3)
        if self._alive("share_hint"):
            self.share_hint.set_text(
                t('已结算 {v0} 个市场 · 成交 {v1} 笔 · 图片 1200×675',
                  v0=stats["settled"], v1=stats["fills"]))

    async def copy_share_image(self) -> None:
        try:
            with self.share_drawer:
                ok = await ui.run_javascript("return KDShare.copyImage()", timeout=10.0)
        except Exception:
            ok = False
        if ok:
            safe_notify(t('图片已复制，去发帖框 Ctrl+V 粘贴'), type="positive")
        else:
            with self.share_drawer:
                await ui.run_javascript("KDShare.download()")
            safe_notify(t('剪贴板不可用，已改为下载图片'), type="warning")

    def _post_share(self, platform: str) -> None:
        async def _go():
            try:
                with self.share_drawer:
                    result = await ui.run_javascript(
                        f"return KDShare.post({json.dumps(platform)})", timeout=300.0)
            except Exception:
                return
            if result == "shared":
                safe_notify(t('已调起系统分享，选择 X / Reddit 即可发送图片'), type="positive")
            elif result == "abort":
                safe_notify(t('已取消分享'), type="info")
            elif result == "copied":
                safe_notify(t('图片已复制，粘贴到发帖框即可'), type="positive")
            elif result == "downloaded":
                safe_notify(t('已下载图片，请在发帖页手动上传'), type="info")
        asyncio.create_task(_go())

    def _reset_page_refs(self) -> None:
        for attr in ("c_avail", "c_avail_ts", "c_expo", "c_pnl", "c_rest", "c_subs",
                     "shard_table", "sub_mini", "pos_table", "order_table",
                     "fill_table", "sub_table", "tr_table",
                     "an_metrics", "an_table", "an_fills", "an_fills_sub",
                     "an_vol", "an_fees", "an_net", "an_pos",
                     "an_ticker_select", "an_vol_info", "an_vol_price_chart",
                     "an_vol_sec_chart", "an_v_trades", "an_v_vol", "an_v_cnt",
                     "an_v_avg", "an_v_peak",
                     "x_bal_hint", "ws_status", "ws_stats", "ws_error", "ws_table",
                     "cf_row", "cf_src_label", "cf_ws_status",
                     "cfb_card", "cf_spread_card", "cf_spread_title",
                     "cf_spread_range", "cf_spread_value",
                     "cf_spread_hint", "cf_spread_chart",
                     "perps_status", "perps_stats", "perps_select", "perps_price",
                     "perps_book", "perps_funding", "perps_error", "perps_table",
                     "sub_cat_select", "sub_freq_select", "sub_ser_select",
                     "_page_spinner", "_orders_spinner", "_orders_sync_label",
                     "status_toggle"):
            setattr(self, attr, None)

    def show_page(self, name: str) -> None:
        if not self._alive("body"):
            return
        if name not in self.allowed_pages():
            name = PAGE_OVER
        self.page = name
        for btn_name, btn in getattr(self, "nav_buttons", {}).items():
            if btn_name == name:
                btn.classes(add="kd-nav-active")
            else:
                btn.classes(remove="kd-nav-active")
        self._reset_page_refs()
        self.body.clear()
        with self.body:
            eyebrow, title, desc = PAGE_META[name]
            with ui.column().classes("kd-page-head w-full gap-1 kd-fade"):
                ui.label(eyebrow).classes("kd-eyebrow")
                ui.label(t(title)).classes("kd-page-title")
                ui.label(t(desc)).classes("kd-page-desc")
            if name == PAGE_OVER:
                self.build_overview()
                self.render_balance()
                self.render_subs()
            elif name == PAGE_TRADE:
                self.build_trade()
            elif name == PAGE_ANALY:
                self.build_analytics()
            elif name == PAGE_SET:
                self.build_settings()
            elif name == PAGE_DONATE:
                self.build_donate()
        # 切页后异步刷新该页数据（带 loading），不阻塞界面构建
        asyncio.create_task(self._after_page_shown(name))

    async def _after_page_shown(self, name: str) -> None:
        """页面构建完成后异步加载最新数据，期间表格显示 loading 遮罩。"""
        if not self.api:
            return
        try:
            if name == PAGE_TRADE:
                # 交易页默认停在持仓 tab，而 tab 的 on_change 不会在初始时触发
                await self.refresh_positions()
            elif name == PAGE_OVER:
                # 概览从本地库重读（毫秒级），不额外打 API
                state = await run.io_bound(
                    db.load_state, self.api.env, self.sess["key_id"], self.status_filter,
                    self.orders_ticker or None, self.fills_ticker or None,
                    self.fills_days, False)
                if state:
                    self.state.update(state)
                    self.render_balance()
                    await self._sync_cid_map()
                    self.render_positions()
                    self.render_subs()
        except Exception:
            pass

    async def load_cached(self) -> None:
        """先用本地库数据渲染一遍，再等接口同步覆盖。"""
        if not self.api:
            return
        try:
            state = await run.io_bound(
                db.load_state, self.api.env, self.sess["key_id"], self.status_filter,
                self.orders_ticker or None, self.fills_ticker or None, self.fills_days, True)
        except Exception:
            return
        self.state.update(state)
        self.render_balance()
        await self._sync_cid_map()
        self.render_positions()
        self.render_orders()
        self.render_subs()
        self.render_fills()
        # 从 DuckDB 恢复 CF 快照（登录后立即可见，不必等下次 API 同步）
        try:
            self.cfb_latest = await run.io_bound(
                db.cfb_latest, self.api.env) or {}
        except Exception:
            self.cfb_latest = {}
        # 登录后立即启动 CFB 实时订阅（不等下一轮 60s 刷新）
        try:
            await self._cf_discover()
            await self._ensure_cfb_sub()
        except Exception:
            pass
        self.render_cf_overview()

    def build_trade(self) -> None:
        with ui.tabs().classes("w-full") as tabs:
            ui.tab(TAB_POS, label=t(TAB_POS), icon="account_balance_wallet").props("no-caps inline-label")
            ui.tab(TAB_ORD, label=t(TAB_ORD), icon="receipt_long").props("no-caps inline-label")
            ui.tab(TAB_FILL, label=t(TAB_FILL), icon="history").props("no-caps inline-label")
            ui.tab(TAB_WS, label=t(TAB_WS), icon="stream").props("no-caps inline-label")
            ui.tab(TAB_SUB, label=t(TAB_SUB), icon="call_split").props("no-caps inline-label")
        with ui.tab_panels(tabs, value=TAB_POS).classes("w-full kd-fade") \
                .style("background: transparent"):
            with ui.tab_panel(TAB_POS):
                self.build_positions()
                self.render_positions()
            with ui.tab_panel(TAB_ORD):
                self.build_orders()
                self.render_orders()
            with ui.tab_panel(TAB_FILL):
                self.build_fills()
                self.render_fills()
            with ui.tab_panel(TAB_WS):
                self.build_data_subscription()
            with ui.tab_panel(TAB_SUB):
                self.build_subaccounts()
                self.render_subs()
        tabs.on_value_change(lambda e: asyncio.create_task(self._on_trade_tab(e.value)))

    async def _on_trade_tab(self, name: str) -> None:
        """切换交易页子页签：立即刷新对应数据（持仓/订单只信 API 最新）。"""
        if not self.api:
            return
        if name == TAB_POS:
            await self.refresh_positions()
        elif name == TAB_ORD:
            await self.refresh_orders()
        elif name == TAB_FILL:
            await self.refresh_fills()
        elif name == TAB_WS:
            await self.refresh_subscription_panel()
        elif name == TAB_SUB:
            await self.refresh_transfers()

    def _ws_subscriber(self) -> ws.TradeSubscriber:
        return ws.get_subscriber(
            self.sess["key_id"], self.sess["pem_path"], self.api.env,
            proxy=store.proxy_url(self.proxy_cfg))

    def build_data_subscription(self) -> None:
        with ui.row().classes("w-full items-center gap-2"):
            ui.label(t('WebSocket 实时成交')).classes("kd-section")
            self.ws_status = ui.label(t('未连接')).classes("kd-key")
            self.ws_stats = ui.label("").classes("text-xs kd-mut")
            ui.space()
            self._api_btn(t('启动连接'), icon="play_arrow", coro=self.start_subscription) \
                .props("flat dense")
            self._api_btn(t('停止连接'), icon="stop", coro=self.stop_subscription) \
                .props("flat dense")
        self.ws_error = ui.label("").classes("text-xs text-red-400")
        ui.label(t('只需选择市场：每 15 秒自动发现当前及即将开盘的 ticker，新窗口自动订阅，旧窗口自动移除。')) \
            .classes("text-xs kd-mut")

        with ui.row().classes("w-full gap-3 items-end no-wrap"):
            self.sub_cat_select = ui.select({}, label=t('品类')).classes("w-48") \
                .props("dense outlined")
            self.sub_freq_select = ui.select({}, label=t('周期')).classes("w-40") \
                .props("dense outlined")
            self._api_btn(icon="refresh", coro=self.reload_subscription_catalog) \
                .props("flat dense").tooltip(t('从 Kalshi 刷新市场目录'))
        with ui.row().classes("w-full gap-3 items-end no-wrap"):
            self.sub_ser_select = ui.select({}, label=t('市场（选择后自动管理 ticker）'), with_input=True) \
                .classes("flex-1").props("dense outlined")
            self._api_btn(t('订阅市场'), icon="add", coro=self.add_subscription) \
                .props("unelevated")

        with ui.row().classes("w-full items-center gap-2"):
            ui.label(t('已订阅市场')).classes("kd-section")
            ui.space()
            self._api_btn(t('取消选中订阅'), icon="remove", coro=self.remove_subscriptions) \
                .props("flat dense")
        self.ws_table = ui.table(
            columns=[
                {"name": "series", "label": t('市场'), "field": "series", "align": "left"},
                {"name": "tickers", "label": t('自动订阅 ticker'), "field": "tickers", "align": "left"},
                {"name": "price", "label": t('最新成交'), "field": "price", "align": "right"},
                {"name": "last_ticker", "label": t('成交 ticker'), "field": "last_ticker", "align": "left"},
                {"name": "time", "label": t('成交时间 / 最近刷新'), "field": "time", "align": "right"},
            ], rows=[], row_key="series", selection="multiple", pagination=10,
        ).classes("w-full")

        ui.separator()
        with ui.row().classes("w-full items-center gap-2"):
            ui.label(t('Kalshi Perps / Invest 实时行情')).classes("kd-section")
            self.perps_status = ui.label(t('未连接')).classes("kd-key")
            self.perps_stats = ui.label("").classes("text-xs kd-mut")
            ui.space()
            self._api_btn(t('刷新市场'), icon="refresh", coro=self.load_perps_markets) \
                .props("flat dense")
            self._api_btn(t('启动'), icon="play_arrow", coro=self.start_perps) \
                .props("flat dense")
            self._api_btn(t('停止'), icon="stop", coro=self.stop_perps) \
                .props("flat dense")
        ui.label(t('独立 perps 交易所（external-api-margin-ws.kalshi.com），订阅 ticker + trade 频道；BTC 永续 ticker 为 KXBTCPERP。')) \
            .classes("text-xs kd-mut")
        with ui.row().classes("w-full gap-3 items-end no-wrap"):
            self.perps_select = ui.select({"KXBTCPERP": "KXBTCPERP"},
                                          label=t('Perps 市场'), value="KXBTCPERP",
                                          with_input=True) \
                .classes("flex-1").props("dense outlined")
        with ui.row().classes("w-full gap-4 items-center"):
            self.perps_price = ui.label("—").classes("text-lg font-semibold kd-mono")
            self.perps_book = ui.label("").classes("text-xs kd-mut")
            self.perps_funding = ui.label("").classes("text-xs kd-mut")
        self.perps_error = ui.label("").classes("text-xs text-red-400")
        self.perps_table = ui.table(
            columns=[
                {"name": "time", "label": t('时间'), "field": "time", "align": "left"},
                {"name": "price", "label": t('价格'), "field": "price", "align": "right"},
                {"name": "count", "label": t('数量'), "field": "count", "align": "right"},
                {"name": "side", "label": t('方向'), "field": "side", "align": "right"},
            ], rows=[], row_key="trade_id", pagination=8,
        ).classes("w-full")

        self.sub_cat_select.on_value_change(lambda e: self._on_sub_category(e.value))
        self.sub_freq_select.on_value_change(lambda _: self._apply_sub_series_filter())
        self._page_timer(2.0, self.refresh_subscription_panel)
        self._page_timer(2.0, self.refresh_perps_panel)
        asyncio.create_task(self._init_subscription_panel())
        asyncio.create_task(self._init_perps_panel())

    async def _init_subscription_panel(self) -> None:
        if not (self.api and self._el("sub_cat_select")):
            return
        try:
            if self._catalog and self._catalog_env == self.api.env:
                catalog = self._catalog
            else:
                catalog = await run.io_bound(db.series_catalog, self.api.env)
                if not catalog:
                    catalog = await run.io_bound(self.api.series_catalog)
                    await run.io_bound(db.save_series_catalog, self.api.env, catalog)
                self._catalog = [s for s in catalog if _allowed_series(s)]
                self._catalog_env = self.api.env
                catalog = self._catalog
        except Exception as ex:
            self.notify(t('市场目录加载失败：{v0}', v0=ex), type="negative")
            return
        select = self._el("sub_cat_select")
        if not select:
            return
        cats = sorted({s["category"] for s in catalog if s.get("category")})
        select.options = {c: t(CATEGORY_CN.get(c, c)) for c in cats}
        select.value = "Crypto" if "Crypto" in cats else (cats[0] if cats else None)
        select.update()
        self._on_sub_category(select.value)
        await self.refresh_subscription_panel()

    def _on_sub_category(self, category: Optional[str]) -> None:
        freq_select = self._el("sub_freq_select")
        if not freq_select:
            return
        freqs = self._freqs_for(category)
        freq_select.options = {f: t(FREQ_CN.get(f, f)) for f in freqs}
        freq_select.value = freqs[0] if freqs else None
        freq_select.update()
        self._apply_sub_series_filter()

    def _apply_sub_series_filter(self) -> None:
        series = self._el("sub_ser_select")
        if not series:
            return
        series.options = self._series_options(
            self.sub_cat_select.value, self.sub_freq_select.value)
        series.value = None
        series.update()

    async def reload_subscription_catalog(self) -> None:
        if not self.api:
            return
        try:
            catalog = await run.io_bound(self.api.series_catalog, True)
            await run.io_bound(db.save_series_catalog, self.api.env, catalog)
        except Exception as ex:
            self.notify(t('市场目录刷新失败：{v0}', v0=ex), type="negative")
            return
        self._catalog = [s for s in catalog if _allowed_series(s)]
        self._catalog_env = self.api.env
        await self._init_subscription_panel()
        self.notify(t('市场目录已刷新（{v0} 个系列）', v0=len(catalog)), type="positive")

    async def start_subscription(self) -> None:
        if not (self.api and self.sess):
            return
        sub = self._ws_subscriber()
        await sub.start()
        self.notify(t('WebSocket 正在连接'), type="info")
        await self.refresh_subscription_panel()

    async def stop_subscription(self) -> None:
        if not (self.api and self.sess):
            return
        await self._ws_subscriber().stop()
        self.notify(t('WebSocket 已停止，订阅列表已保留'), type="info")
        await self.refresh_subscription_panel()

    async def add_subscription(self) -> None:
        select = self._el("sub_ser_select")
        series_ticker = (select.value or "").strip() if select else ""
        if not series_ticker:
            self.notify(t('请先选择要订阅的市场'), type="warning")
            return
        sub = self._ws_subscriber()
        await sub.add_series(series_ticker)
        await sub.start()
        select.value = None
        select.update()
        count = len(sub.snapshot()["series_tickers"].get(series_ticker) or [])
        self.notify(t('已订阅 {v0}：当前 {v1} 个 ticker，之后自动切换', v0=series_ticker, v1=count), type="positive")
        await self.refresh_subscription_panel()

    async def remove_subscriptions(self) -> None:
        table = self._el("ws_table")
        if not table:
            return
        series = {r.get("series") for r in (table.selected or [])}
        if not series:
            self.notify(t('请先在表格中勾选要取消的市场'), type="warning")
            return
        sub = self._ws_subscriber()
        await sub.set_series(sub.series - series)
        table.selected = []
        self.notify(t('已取消 {v0} 个市场及其自动 ticker 订阅', v0=len(series)), type="positive")
        await self.refresh_subscription_panel()

    async def refresh_subscription_panel(self) -> None:
        if self._ws_panel_busy or not (self.api and self.sess and self._el("ws_table")):
            return
        self._ws_panel_busy = True
        try:
            sub = self._ws_subscriber()
            snap = sub.snapshot()
            tickers = snap["tickers"]
            latest = await run.io_bound(db.market_trades_latest, self.api.env, tickers) \
                if tickers else {}
            # 全表 COUNT 在百万行库上每次都要几十毫秒，2 秒一次没必要：20 秒刷一次
            if time.time() - self._ws_total_ts > 20:
                self._ws_total = await run.io_bound(db.market_trades_count, self.api.env)
                self._ws_total_ts = time.time()
            total = self._ws_total
            table = self._el("ws_table")
            if not table:
                return
            selected = {r.get("series") for r in (table.selected or [])}
            rows = []
            for series in snap["series"]:
                active = snap["series_tickers"].get(series) or []
                trades = [latest[t] for t in active if latest.get(t)]
                last = max(trades, key=lambda r: r.get("ts") or 0) if trades else {}
                shown = ", ".join(active[:3]) + (" …" if len(active) > 3 else "")
                rows.append({
                    "series": series,
                    "tickers": t('{v0} 个 · {v1}', v0=len(active), v1=shown or t('等待发现')),
                    "price": usd(last.get("price")) if last else "—",
                    "last_ticker": last.get("ticker") or "—",
                    "time": (fmt_ts(last.get("ts")) if last else
                             t('刷新 {v0}', v0=fmt_ts(snap['last_market_refresh']))),
                })
            table.rows = rows
            table.selected = [r for r in rows if r["series"] in selected]
            table.update()
            status_text = {"connected": t('已连接'), "connecting": t('连接中'),
                           "error": t('连接异常'), "stopped": t('已停止')}.get(
                               snap["status"], snap["status"])
            if el := self._el("ws_status"):
                el.set_text(status_text)
            if el := self._el("ws_stats"):
                el.set_text(t('市场 {v0} · 自动 ticker {v1} · 收到 {v2} · 本次落库 {v3} · 库内累计 {v4}', v0=len(snap['series']), v1=len(tickers), v2=snap['msg_count'], v3=snap['saved_count'], v4=total))
            if el := self._el("ws_error"):
                el.set_text("; ".join(x for x in (
                    snap["last_error"], snap["last_market_error"]) if x))
        except Exception as ex:
            if el := self._el("ws_error"):
                el.set_text(str(ex)[:300])
        finally:
            self._ws_panel_busy = False

    # ---------- Perps（Kalshi Invest）实时行情 ----------
    def _perps_subscriber(self) -> ws.PerpsSubscriber:
        return ws.get_perps_subscriber(
            self.sess["key_id"], self.sess["pem_path"], self.api.env,
            proxy=store.proxy_url(self.proxy_cfg))

    async def _init_perps_panel(self) -> None:
        if not (self.api and self.sess):
            return
        await self.load_perps_markets(silent=True)
        await self.refresh_perps_panel()

    async def load_perps_markets(self, silent: bool = False) -> None:
        if not (self.api and self.sess):
            return
        try:
            rows = await run.io_bound(self._perps_subscriber().markets)
        except Exception as ex:
            if el := self._el("perps_error"):
                el.set_text(t('perps 市场加载失败：{v0}', v0=str(ex)[:280]))
            if not silent:
                self.notify(t('perps 市场加载失败：{v0}', v0=ex), type="negative")
            return
        select = self._el("perps_select")
        if select is None:
            return
        options = {r["ticker"]: (f'{r["ticker"]} · {r["title"]}'
                                 if r["title"] else r["ticker"]) for r in rows}
        select.options = options
        if select.value not in options:
            select.value = ("KXBTCPERP" if "KXBTCPERP" in options else
                            (rows[0]["ticker"] if rows else None))
        select.update()
        if not silent:
            self.notify(t('perps 市场已刷新（{v0} 个）', v0=len(rows)), type="positive")

    async def start_perps(self) -> None:
        if not (self.api and self.sess):
            return
        select = self._el("perps_select")
        ticker = ((select.value if select else "") or "KXBTCPERP").strip().upper()
        sub = self._perps_subscriber()
        await sub.set_tickers({ticker})
        await sub.start()
        self.notify(t('Perps 订阅已启动：{v0}', v0=ticker), type="info")
        await self.refresh_perps_panel()

    async def stop_perps(self) -> None:
        if not (self.api and self.sess):
            return
        await self._perps_subscriber().stop()
        self.notify(t('Perps 订阅已停止'), type="info")
        await self.refresh_perps_panel()

    async def refresh_perps_panel(self) -> None:
        if self._perps_panel_busy or not (self.api and self.sess
                                          and self._el("perps_table")):
            return
        self._perps_panel_busy = True
        try:
            snap = self._perps_subscriber().snapshot()
            select = self._el("perps_select")
            ticker = ((select.value if select else "") or
                      (snap["tickers"][0] if snap["tickers"] else "") or "KXBTCPERP")
            row = snap["latest"].get(ticker) or {}
            if el := self._el("perps_price"):
                el.set_text(perps_price(row.get("price")))
            if el := self._el("perps_book"):
                el.set_text(f"Bid {perps_price(row.get('bid'))} × {row.get('bid_size') or 0:g}"
                            f"  Ask {perps_price(row.get('ask'))} × {row.get('ask_size') or 0:g}")
            if el := self._el("perps_funding"):
                rate = row.get("funding_rate")
                next_ms = row.get("next_funding_time")
                text = t('资金费率 {v0:.4f}%', v0=rate * 100) if rate is not None else ""
                if next_ms:
                    text += t(' · 下次 {v0}', v0=fmt_ts(next_ms / 1000))
                el.set_text(text)

            try:
                trades = await run.io_bound(db.perps_trades_recent,
                                            self.api.env, ticker, 20)
            except Exception:
                trades = [r for r in snap["recent"] if r.get("ticker") == ticker][:20]
            total = await run.io_bound(db.perps_trades_count, self.api.env)
            table = self._el("perps_table")
            if table is None:
                return
            table.rows = [{
                "trade_id": r.get("trade_id") or "",
                "time": fmt_ts(r.get("ts")),
                "price": perps_price(r.get("price")),
                "count": f"{r.get('count') or 0:g}",
                "side": (t('主动买') if r.get("side") == "bid" else
                         t('主动卖') if r.get("side") == "ask" else (r.get("side") or "")),
            } for r in trades]
            table.update()

            status_text = {"connected": t('已连接'), "connecting": t('连接中'),
                           "error": t('连接异常'), "stopped": t('已停止')}.get(
                               snap["status"], snap["status"])
            if el := self._el("perps_status"):
                el.set_text(status_text)
            if el := self._el("perps_stats"):
                el.set_text(t('{v0} · ticker {v1} · trade {v2} · 本次落库 {v3} · 库内累计 {v4}', v0=ticker, v1=snap['ticker_count'], v2=snap['trade_count'], v3=snap['saved_count'], v4=total))
            if el := self._el("perps_error"):
                el.set_text(snap["last_error"] or "")
        except Exception as ex:
            if el := self._el("perps_error"):
                el.set_text(str(ex)[:300])
        finally:
            self._perps_panel_busy = False

    # ---------- 分析 ----------
    def build_analytics(self) -> None:
        self._build_market_analytics()

    def _build_market_analytics(self) -> None:
        self._an_vol_busy = False
        with ui.row().classes("w-full items-center gap-2"):
            ui.label(t('统计口径 · 近 30 天')).classes("kd-section")
            ui.space()
            ui.button(t('重新统计'), icon="refresh",
                      on_click=lambda: asyncio.create_task(self.load_analytics())) \
                .props("flat dense")
        self.an_metrics = ui.row().classes(
            "kd-metric-row w-full no-wrap items-stretch")
        with self.an_metrics:
            self.an_fills, self.an_fills_sub = self._metric(t('近 30 天成交笔数'), with_sub=True)
            self.an_vol = self._metric(t('近 30 天成交额'))
            self.an_fees = self._metric(t('近 30 天手续费'))
            self.an_net = self._metric(t('已结算净盈亏'))
            self.an_pos = self._metric(t('当前持仓数'))
        ui.label(t('成交额 Top 市场')).classes("kd-section")
        self.an_table = ui.table(
            columns=[
                {"name": "ticker", "label": t('市场'), "field": "ticker", "align": "left"},
                {"name": "fills", "label": t('成交笔数'), "field": "fills", "align": "right"},
                {"name": "contracts", "label": t('合约数'), "field": "contracts", "align": "right"},
                {"name": "volume", "label": t('成交额'), "field": "volume", "align": "right"},
            ],
            rows=[], row_key="ticker", pagination=10,
        ).classes("w-full")
        ui.label(t('单 ticker 成交量分布（成交量 = 价格 × 张数）')).classes("kd-section")
        with ui.row().classes("w-full gap-3 items-end no-wrap"):
            self.an_ticker_select = ui.select({}, label="ticker", with_input=True) \
                .classes("flex-1").props("dense outlined")
            self._api_btn(t('刷新分布'), icon="refresh",
                          coro=self.load_ticker_volume).props("flat dense")
        self.an_vol_info = ui.label(t('选择 ticker 后统计本地库实时成交')) \
            .classes("text-xs kd-mut")
        with ui.row().classes("kd-metric-row w-full no-wrap items-stretch"):
            self.an_v_trades = self._metric(t('成交笔数'))
            self.an_v_vol = self._metric(t('总成交量'))
            self.an_v_cnt = self._metric(t('总张数'))
            self.an_v_avg = self._metric(t('单秒均量'))
            self.an_v_peak = self._metric(t('峰值秒量'))
        with ui.row().classes("w-full gap-3 items-start no-wrap"):
            with ui.card().classes("flex-1 min-w-0 gap-1 p-2 rounded-lg") \
                    .props("flat dense"):
                ui.label(t('成交量分布 · 按价格档')).classes("text-xs kd-mut")
                self.an_vol_price_chart = ui.echart(
                    self._vol_price_options([], 0.0)).classes("w-full h-64")
            with ui.card().classes("flex-1 min-w-0 gap-1 p-2 rounded-lg") \
                    .props("flat dense"):
                ui.label(t('每秒成交量分布')).classes("text-xs kd-mut")
                self.an_vol_sec_chart = ui.echart(
                    self._vol_second_options([])).classes("w-full h-64")
        self.an_ticker_select.on_value_change(
            lambda _: asyncio.create_task(self.load_ticker_volume()))
        self._page_timer(10.0, self.load_ticker_volume)
        asyncio.create_task(self.load_analytics())
        asyncio.create_task(self._init_ticker_volume())

    async def load_analytics(self) -> None:
        if not self.api:
            return
        try:
            data = await run.io_bound(db.analytics, self.api.env)
        except Exception as ex:
            self.notify(t('统计失败：{v0}', v0=ex), type="negative")
            return
        f = data.get("fills") or {}
        s = data.get("settlements") or {}
        if el := self._el("an_fills"):
            el.set_text(str(f.get("n") or 0))
        if el := self._el("an_fills_sub"):
            el.set_text(t('{v0:g} 张合约', v0=f.get('contracts', 0)))
        if el := self._el("an_vol"):
            el.set_text(usd(f.get("volume")))
        if el := self._el("an_fees"):
            el.set_text(usd(f.get("fees")))
        if el := self._el("an_net"):
            el.set_text(usd(s.get("net"), signed=True))
        if el := self._el("an_pos"):
            el.set_text(str(data.get("position_count") or 0))
        if table := self._el("an_table"):
            table.rows = [{
                "ticker": r.get("ticker") or "",
                "fills": str(r.get("fills") or 0),
                "contracts": f"{r.get('contracts') or 0:g}",
                "volume": usd(r.get("volume")),
            } for r in (data.get("top_markets") or [])]
            table.update()

    @staticmethod
    def _vol_price_options(prices: list, total: float) -> dict:
        """成交量按价格档分布：柱状为成交量，折线为累计占比。"""
        labels = [f"{round(float(r.get('price') or 0) * 100)}¢" for r in prices]
        volume = [round(float(r.get("volume") or 0), 4) for r in prices]
        cum, acc = [], 0.0
        for v in volume:
            acc += v
            cum.append(round(acc / total * 100, 2) if total else 0.0)
        return {
            "animationDurationUpdate": 250,
            "grid": {"left": 56, "right": 46, "top": 30, "bottom": 28},
            "tooltip": {"trigger": "axis"},
            "legend": {"top": 0, "textStyle": {"color": "#888", "fontSize": 10}},
            "xAxis": {"type": "category", "data": labels,
                      "axisLabel": {"fontSize": 9, "color": "#888"},
                      "axisLine": {"lineStyle": {"color": "#333"}}},
            "yAxis": [
                {"type": "value", "name": t('成交量 $'),
                 "axisLabel": {"fontSize": 9, "color": "#888"},
                 "splitLine": {"lineStyle": {"color": "#222"}}},
                {"type": "value", "name": t('累计 %'), "min": 0, "max": 100,
                 "axisLabel": {"fontSize": 9, "color": "#888"},
                 "splitLine": {"show": False}},
            ],
            "series": [
                {"name": t('成交量'), "type": "bar", "data": volume,
                 "itemStyle": {"color": "rgba(53,224,161,.55)"}},
                {"name": t('累计占比'), "type": "line", "yAxisIndex": 1, "data": cum,
                 "showSymbol": False,
                 "lineStyle": {"color": "#e0b341", "width": 1.4},
                 "itemStyle": {"color": "#e0b341"}},
            ],
        }

    @staticmethod
    def _vol_second_options(seconds: list) -> dict:
        """同一 ticker 每秒成交量（价格 × 张数）柱状时序。"""
        data = [[int(r.get("sec") or 0) * 1000, round(float(r.get("volume") or 0), 4)]
                for r in seconds]
        return {
            "animationDurationUpdate": 250,
            "grid": {"left": 56, "right": 20, "top": 26, "bottom": 40},
            "tooltip": {"trigger": "axis"},
            "xAxis": {"type": "time",
                      "axisLabel": {"fontSize": 9, "color": "#888"},
                      "axisLine": {"lineStyle": {"color": "#333"}}},
            "yAxis": {"type": "value", "name": t('成交量 $'),
                      "axisLabel": {"fontSize": 9, "color": "#888"},
                      "splitLine": {"lineStyle": {"color": "#222"}}},
            "dataZoom": [{"type": "inside"},
                         {"type": "slider", "height": 12, "bottom": 6,
                          "borderColor": "#222",
                          "fillerColor": "rgba(53,224,161,.12)"}],
            "series": [{"name": t('每秒成交量'), "type": "bar", "data": data,
                        "itemStyle": {"color": "rgba(53,224,161,.5)"}}],
        }

    async def _init_ticker_volume(self) -> None:
        if not (self.api and self._el("an_ticker_select")):
            return
        try:
            rows = await run.io_bound(db.market_tickers_recent, self.api.env, 300)
        except Exception as ex:
            self.notify(t('ticker 列表加载失败：{v0}', v0=ex), type="negative")
            return
        select = self._el("an_ticker_select")
        if not select:
            return
        options = {r["ticker"]: t('{v0} · {v1} 笔', v0=r['ticker'], v1=int(r.get('n') or 0))
                   for r in rows}
        select.options = options
        select.value = (select.value if select.value in options else
                        (rows[0]["ticker"] if rows else None))
        select.update()
        await self.load_ticker_volume()

    async def load_ticker_volume(self) -> None:
        """统计当前 ticker 的成交量：按价格档 + 按秒两张分布图。"""
        select = self._el("an_ticker_select")
        if not (self.api and select and select.value):
            return
        if getattr(self, "_an_vol_busy", False):
            return
        ticker = select.value
        self._an_vol_busy = True
        try:
            data = await run.io_bound(db.ticker_volume_stats, self.api.env, ticker)
        except Exception as ex:
            if el := self._el("an_vol_info"):
                el.set_text(t('{v0} 统计失败：{v1}', v0=ticker, v1=str(ex)[:120]))
            return
        finally:
            self._an_vol_busy = False
        cur = self._el("an_ticker_select")
        if not cur or cur.value != ticker:
            return
        s = data["summary"]
        secs = data["seconds"]
        avg = (s["volume"] / s["seconds"]) if s["seconds"] else 0.0
        peak = max((float(r.get("volume") or 0) for r in secs), default=0.0)
        if el := self._el("an_v_trades"):
            el.set_text(f"{s['trades']:,}")
        if el := self._el("an_v_vol"):
            el.set_text(usd(s["volume"]))
        if el := self._el("an_v_cnt"):
            el.set_text(f"{s['count']:,.0f}")
        if el := self._el("an_v_avg"):
            el.set_text(usd(avg))
        if el := self._el("an_v_peak"):
            el.set_text(usd(peak))
        if el := self._el("an_vol_info"):
            if s["trades"]:
                el.set_text(t('{v0} · {v1} 个价格档 · {v2} 个有成交秒 · {v3} → {v4}', v0=ticker, v1=s['price_levels'], v2=s['seconds'], v3=fmt_ts(s['first_ts']), v4=fmt_ts(s['last_ts'])))
            else:
                el.set_text(t('{v0} 暂无实时成交数据', v0=ticker))
        if chart := self._el("an_vol_price_chart"):
            chart.options.clear()
            chart.options.update(self._vol_price_options(data["prices"], s["volume"]))
            chart.update()
        if chart := self._el("an_vol_sec_chart"):
            chart.options.clear()
            chart.options.update(self._vol_second_options(secs))
            chart.update()

    # ---------- 概览 ----------
    def _metric(self, title: str, with_sub: bool = False):
        with ui.column().classes("kd-metric gap-0"):
            ui.label(title).classes("kd-metric-label")
            lbl = ui.label("—").classes("kd-metric-value")
            sub = ui.label("").classes("kd-metric-sub") if with_sub else None
        return (lbl, sub) if with_sub else lbl

    def build_overview(self) -> None:
        with ui.row().classes("kd-metric-row w-full no-wrap items-stretch"):
            self.c_avail, self.c_avail_ts = self._metric(t('可用余额'), with_sub=True)
            self.c_expo = self._metric(t('持仓敞口'))
            self.c_pnl = self._metric(t('已实现盈亏'))
            self.c_rest = self._metric(t('在挂订单'))
            self.c_subs = self._metric(t('子账户数'))

        # CF Benchmarks 行情条（常驻，走 Kalshi 转发端点）
        with ui.column().classes("w-full gap-2"):
            with ui.row().classes("w-full items-center gap-2"):
                ui.label("CF BENCHMARKS").classes("kd-section")
                self.cf_src_label = ui.label(t('数据源：Kalshi 转发')).classes("text-xs kd-mut")
                self.cf_ws_status = ui.label(t('实时订阅未启动')).classes("kd-key")
                ui.space()
                self._api_btn(icon="play_arrow", coro=self.start_cfb) \
                    .props("flat dense round").tooltip(t('启动 CFB WebSocket 实时订阅'))
                self._api_btn(icon="stop", coro=self.stop_cfb) \
                    .props("flat dense round").tooltip(t('停止 CFB 实时订阅'))
                self._api_btn(icon="refresh", coro=self.refresh_cf) \
                    .props("flat dense round").tooltip(t('立即刷新 CF 价格'))
            self.cf_row = ui.row().classes("w-full gap-3 no-wrap items-stretch")
            with self.cf_row:
                ui.label(t('加载中…')).classes("text-xs kd-mut")
        self._page_timer(2.0, self.refresh_cf_live)

        with ui.row().classes("w-full gap-8 items-start"):
            with ui.column().classes("flex-1 min-w-[380px] gap-2"):
                ui.label(t('分片余额分布')).classes("kd-section")
                self.shard_table = ui.table(
                    columns=[
                        {"name": "shard", "label": "shard", "field": "shard", "align": "center"},
                        {"name": "balance", "label": t('余额'), "field": "balance", "align": "right"},
                        {"name": "pct", "label": t('占比'), "field": "pct", "align": "right"},
                    ],
                    rows=[], row_key="id", pagination=5,
                ).classes("w-full")
            with ui.column().classes("flex-1 min-w-[380px] gap-2"):
                ui.label(t('子账户余额')).classes("kd-section")
                self.sub_mini = ui.table(
                    columns=[
                        {"name": "shard", "label": "shard", "field": "shard", "align": "center"},
                        {"name": "sub", "label": t('子账户'), "field": "sub", "align": "center"},
                        {"name": "balance", "label": t('余额'), "field": "balance", "align": "right"},
                        {"name": "updated", "label": t('更新时间'), "field": "updated", "align": "left"},
                    ],
                    rows=[], row_key="id", pagination=5,
                ).classes("w-full")

    # ---------- 持仓 ----------
    def build_positions(self) -> None:
        with ui.row().classes("w-full items-center gap-2"):
            self._api_btn(t('手动交易'), icon="add", coro=self.open_trade) \
                .props("unelevated dense")
            self._api_btn(t('动量交易'), icon="trending_up",
                          coro=lambda: self.open_trade(momentum=True)) \
                .props("unelevated dense color=positive")
            self._api_btn(t('刷新持仓'), icon="refresh", coro=self.refresh_positions) \
                .props("dense flat")
            ui.label(t('选中任意持仓行 → 查看实时行情并直接平仓 / 买入 / 卖出；动量交易方向由你手动选择，上涨腿仅作参考')).classes("text-xs kd-mut")
        self.pos_table = ui.table(
            columns=[
                {"name": "ticker", "label": t('市场'), "field": "ticker", "align": "left", "sortable": True},
                {"name": "side", "label": t('方向'), "field": "side", "align": "center"},
                {"name": "qty", "label": t('数量'), "field": "qty", "align": "right"},
                {"name": "exposure", "label": t('敞口'), "field": "exposure", "align": "right"},
                {"name": "pnl", "label": t('已实现盈亏'), "field": "pnl", "align": "right"},
                {"name": "resting", "label": t('在挂'), "field": "resting", "align": "right"},
                {"name": "shard", "label": "shard", "field": "shard", "align": "center"},
                {"name": "cid", "label": "cid", "field": "cid", "align": "left"},
                {"name": "act", "label": t('操作'), "field": "act", "align": "center"},
            ],
            rows=[], row_key="id", pagination=12, selection="single",
            on_select=self.on_pos_select,
        ).classes("w-full")
        self.pos_table.add_slot("body-cell-ticker", '''
            <q-td :props="props">
                <span class="cursor-pointer" @click="e => e.target.closest('tr')
                    .querySelector('.q-checkbox').click()">{{ props.value }}</span>
            </q-td>
        ''')
        self.pos_table.add_slot("body-cell-act", t('\n            <q-td :props="props" class="text-center">\n                <q-btn dense flat size="sm" color="primary" label="交易"\n                    @click="e => e.target.closest(\'tr\').querySelector(\'.q-checkbox\').click()" />\n            </q-td>\n        '))

    def on_pos_select(self, e) -> None:
        if not e.selection:
            return
        row = e.selection[0]
        self.pos_table.selected = []
        p = self.pos_by_ticker.get(row.get("id"))
        if not p:
            return
        leg = "yes" if p["yes_qty"] > 0 else "no"
        qty = int(p["yes_qty"] or p["no_qty"])
        # 持仓平仓通常是挂单等价格，默认用 GTC 而非 IOC（IOC 未成交会立即消失）
        asyncio.create_task(self.open_trade(p["ticker"], leg=leg, qty=qty,
                                            prefer_tif="good_till_canceled"))

    # ---------- 订单 ----------
    def build_orders(self) -> None:
        with ui.row().classes("w-full items-center gap-2"):
            self.status_toggle = ui.toggle(
                {"all": t('全部'), "resting": t('在挂'), "executed": t('已成交'), "canceled": t('已撤')},
                value="resting",
                on_change=self._on_status_change,
            ).props("dense")
            self.ord_ticker_input = ui.input(t('市场 ticker 过滤'), placeholder=t('留空 = 全部')) \
                .classes("w-64").props("dense outlined clearable")
            self._api_btn(t('刷新'), icon="refresh", coro=self._on_order_query).props("dense flat")
            self._orders_sync_label = ui.label("").classes("text-xs kd-mut font-mono w-20")
            ui.label(t('自动每 {v0} 秒同步 · 下单/撤单后立即刷新 · 选中在挂订单行即可撤单', v0=self.refresh_interval)).classes("text-xs kd-mut")
        # 同步中的醒目加载条：转圈 + 文案（默认隐藏）
        self._orders_spinner = ui.row().classes(
            "w-full justify-center items-center gap-3 py-3").style("color:#35e0a1")
        with self._orders_spinner:
            ui.spinner(size="md", color="green")
            ui.label(t('正在同步最新数据…')).classes("text-xs font-mono")
        self._orders_spinner.set_visibility(False)
        self.order_table = ui.table(
            columns=[
                {"name": "act", "label": t('操作'), "field": "act", "align": "center"},
                {"name": "time_utc", "label": "UTC", "field": "time_utc", "align": "left"},
                {"name": "time_et", "label": t('美东'), "field": "time_et", "align": "left"},
                {"name": "time_bj", "label": t('北京'), "field": "time_bj", "align": "left"},
                {"name": "ticker", "label": t('市场'), "field": "ticker", "align": "left"},
                {"name": "side", "label": t('方向'), "field": "side", "align": "center"},
                {"name": "price", "label": t('价格'), "field": "price", "align": "right"},
                {"name": "count", "label": t('数量'), "field": "count", "align": "right"},
                {"name": "filled", "label": t('成交'), "field": "filled", "align": "right"},
                {"name": "remaining", "label": t('剩余'), "field": "remaining", "align": "right"},
                {"name": "status", "label": t('状态'), "field": "status", "align": "center"},
                {"name": "result", "label": t('结算'), "field": "result", "align": "center"},
                {"name": "shard", "label": "shard", "field": "shard", "align": "center"},
            ],
            rows=[], row_key="id", pagination=15, selection="single",
            on_select=self.on_order_select,
        ).classes("w-full")
        self.order_table.add_slot("body-cell-result", t('\n            <q-td :props="props" class="text-center">\n                <span v-if="props.value === \'win\'"\n                      style="color:#35e0a1;font-weight:700">赢</span>\n                <span v-else-if="props.value === \'loss\'"\n                      style="color:#ff5c5c;font-weight:700">输</span>\n                <span v-else-if="props.value === \'n/a\'"\n                      style="color:#8b93a7;font-size:11px">非二元</span>\n                <span v-else style="color:#3c4455">—</span>\n            </q-td>\n        '))
        self.order_table.add_slot("body-cell-ticker", '''
            <q-td :props="props">
                <span class="cursor-pointer" @click="e => e.target.closest('tr')
                    .querySelector('.q-checkbox').click()">{{ props.value }}</span>
            </q-td>
        ''')
        self.order_table.add_slot("body-cell-act", '''
            <q-td :props="props" class="text-center">
                <div class="row items-center justify-center gap-1">
                    <q-btn dense flat size="sm" color="primary" label="''' + t('详情') + '''"
                        @click="() => $parent.$emit('row_action', {id: props.row.id, action: 'detail'})" />
                    <q-btn v-if="props.row.status === 'resting'" dense flat size="sm"
                        color="negative" label="''' + t('撤单') + '''"
                        @click="() => $parent.$emit('row_action', {id: props.row.id, action: 'cancel'})" />
                </div>
            </q-td>
        ''')
        self.order_table.on('row_action', self._on_order_row_action)

    async def _on_status_change(self, e) -> None:
        """切换 全部/在挂/已成交/已撤：显示 loading → 拉最新数据 → 渲染。"""
        v = e.value
        self.status_filter = None if v == "all" else v
        # 切换即从服务器刷新最新数据（不再只查本地缓存）
        await self.refresh_orders()

    async def _on_order_query(self) -> None:
        """手动刷新订单：应用 ticker 过滤 → 调 API → 落库 → 读库。"""
        self.orders_ticker = (self.ord_ticker_input.value or "").strip()
        await self.refresh_orders()

    def on_order_select(self, e) -> None:
        if not e.selection:
            return
        row = e.selection[0]
        self.order_table.selected = []
        asyncio.create_task(self.open_order(row.get("id")))

    def _on_order_row_action(self, e) -> None:
        """操作列按钮：details 打开详情，cancel 直接撤单。"""
        args = e.args if isinstance(e.args, dict) else {}
        oid = str(args.get("id") or "")
        raw = self.order_by_id.get(oid)
        self.order_table.selected = []
        if not raw:
            return
        if args.get("action") == "cancel" and raw.get("status") == "resting":
            asyncio.create_task(self.cancel_order(raw))
        else:
            asyncio.create_task(self.open_order(oid))

    # ---------- 成交 ----------
    def build_fills(self) -> None:
        with ui.row().classes("w-full items-center gap-2"):
            self.fill_ticker_input = ui.input(t('市场 ticker 过滤'), placeholder=t('留空 = 全部')) \
                .classes("w-64").props("dense outlined clearable")
            self.fill_days_select = ui.select(
                {3: t('近 3 天'), 7: t('近 7 天'), 30: t('近 30 天'), 0: t('不限')},
                value=3, label=t('时间范围'),
            ).classes("w-36")
            self._api_btn(t('查询'), icon="search", coro=self._on_fill_query).props("dense flat")
        self.fill_table = ui.table(
            columns=[
                {"name": "time", "label": t('时间'), "field": "time", "align": "left"},
                {"name": "ticker", "label": t('市场'), "field": "ticker", "align": "left"},
                {"name": "action", "label": t('动作'), "field": "action", "align": "center"},
                {"name": "side", "label": t('方向'), "field": "side", "align": "center"},
                {"name": "price", "label": t('成交价'), "field": "price", "align": "right"},
                {"name": "count", "label": t('数量'), "field": "count", "align": "right"},
                {"name": "role", "label": t('角色'), "field": "role", "align": "center"},
                {"name": "order", "label": t('订单'), "field": "order", "align": "left"},
            ],
            rows=[], row_key="id", pagination=20,
        ).classes("w-full")

    async def _on_fill_query(self) -> None:
        if self._fills_busy:
            return
        self.fills_ticker = (self.fill_ticker_input.value or "").strip()
        days = self.fill_days_select.value
        self.fills_days = None if not days else int(days)
        await self.refresh_fills()

    # ---------- 子账户 / 分片 ----------
    def build_subaccounts(self) -> None:
        with ui.column().classes("w-full gap-2"):
            ui.label(t('子账户余额（含各 shard）')).classes("kd-section")
            self.sub_table = ui.table(
                columns=[
                    {"name": "shard", "label": "shard", "field": "shard", "align": "center"},
                    {"name": "sub", "label": t('子账户'), "field": "sub", "align": "center"},
                    {"name": "balance", "label": t('余额'), "field": "balance", "align": "right"},
                    {"name": "updated", "label": t('更新时间'), "field": "updated", "align": "left"},
                ],
                rows=[], row_key="id", pagination=10,
            ).classes("w-full")

        with ui.row().classes("w-full gap-10 items-start"):
            with ui.column().classes("flex-1 min-w-[380px] gap-2"):
                ui.label(t('同 shard 子账户转账')).classes("kd-section")
                with ui.row().classes("gap-2"):
                    self.t_from = ui.number(t('从子账户'), value=0, min=0, precision=0).classes("w-28")
                    self.t_to = ui.number(t('到子账户'), value=1, min=0, precision=0).classes("w-28")
                    self.t_shard = ui.number(t('shard（可空）'), value=None, precision=0).classes("w-32")
                self.t_amt = ui.number(t('金额（美元）'), value=10.0, min=0.01, step=1.0,
                                       precision=2).classes("w-44")
                self._api_btn(t('提交转账'), icon="swap_horiz", coro=self.do_transfer_sub) \
                    .props("unelevated")
                ui.label(t('amount_cents 为整数美分，由系统自动换算。')).classes("text-xs kd-mut")

            with ui.column().classes("flex-1 min-w-[380px] gap-2"):
                ui.label(t('跨 shard 转账')).classes("kd-section")
                self.x_bal_hint = ui.label(t('各分片余额：—')).classes("text-xs kd-mut")
                with ui.row().classes("gap-2"):
                    self.x_from = ui.number(t('源 shard'), value=0, min=0, precision=0).classes("w-28")
                    self.x_to = ui.number(t('目标 shard'), value=2, min=0, precision=0).classes("w-28")
                    self.x_amt = ui.number(t('金额（美元）'), value=10.0, min=0.01, step=1.0,
                                           precision=2).classes("w-40")
                with ui.row().classes("gap-2"):
                    self.x_src = ui.select({"event_contract": "event_contract", "margined": "margined"},
                                           value="event_contract", label=t('源类型')).classes("w-40")
                    self.x_dst = ui.select({"event_contract": "event_contract", "margined": "margined"},
                                           value="event_contract", label=t('目标类型')).classes("w-40")
                self._api_btn(t('提交跨 shard 转账'), icon="sync_alt", coro=self.do_transfer_shard) \
                    .props("unelevated")
                ui.label(t('金额按 centicents（1 美元 = 10000）提交。')).classes("text-xs kd-mut")

        with ui.column().classes("w-full gap-2"):
            with ui.row().classes("items-center gap-2"):
                ui.label(t('创建子账户 / 转账记录')).classes("kd-section")
                self.new_sub_shard = ui.number(t('指定 shard（可空）'), value=None, precision=0) \
                    .classes("w-44")
                self._api_btn(t('创建'), icon="add", coro=self.do_create_subaccount).props("dense")
                ui.space()
                self._api_btn(t('刷新转账记录'), icon="refresh",
                              coro=self.refresh_transfers).props("dense flat")
            self.tr_table = ui.table(
                columns=[
                    {"name": "time", "label": t('时间'), "field": "time", "align": "left"},
                    {"name": "type", "label": t('类型'), "field": "type", "align": "center"},
                    {"name": "amount", "label": t('金额'), "field": "amount", "align": "right"},
                    {"name": "from", "label": t('从'), "field": "from", "align": "center"},
                    {"name": "to", "label": t('到'), "field": "to", "align": "center"},
                ],
                rows=[], row_key="id", pagination=8,
            ).classes("w-full")
        self.render_balance()      # 用本地快照先填充「各分片余额」

    # ---------- 设置 ----------
    def build_settings(self) -> None:
        tab = getattr(self, "settings_tab", "系统设置")
        with ui.tabs().classes("w-full") as tabs:
            ui.tab("系统设置", label=t("系统设置"), icon="settings").props("no-caps inline-label")
            ui.tab("用户管理", label=t("用户管理"), icon="group").props("no-caps inline-label")
        with ui.tab_panels(tabs, value=tab).classes("w-full kd-fade") \
                .style("background: transparent"):
            with ui.tab_panel("系统设置"):
                self.build_system_settings()
            with ui.tab_panel("用户管理"):
                self.build_user_management()
        tabs.on_value_change(lambda e: setattr(self, "settings_tab", e.value))

    def build_system_settings(self) -> None:
        with ui.column().classes("w-full max-w-[760px] gap-2"):
            ui.label(t('同步')).classes("kd-section")
            with ui.row().classes("items-center gap-2"):
                self.ri_input = ui.number(t('自动刷新间隔（秒）'), value=self.refresh_interval,
                                          min=5, max=3600, precision=0).classes("w-52")
                ui.button(t('保存'), icon="schedule", on_click=self.do_save_interval) \
                    .props("unelevated dense")
            ui.label(t('默认 60 秒；保存后立即生效并写入 data/config.json。')) \
                .classes("text-xs kd-mut")
            self.lang_select = ui.select(
                {"en": "English", "zh": "中文"}, value=get_lang(), label=t("语言"),
                on_change=self.on_language_change,
            ).classes("w-52").props("dense outlined")
        ui.separator()

        with ui.column().classes("w-full max-w-[760px] gap-2"):
            ui.label(t('当前连接')).classes("kd-section")
            ui.label(t('环境：{v0}\u3000({v1})', v0=t(ENV_LABEL['prod']), v1=self.api.base_url)).classes("text-sm")
            ui.label(f"Key ID: {store.mask_key(self.sess['key_id'])}").classes("text-sm font-mono")
            ui.label(t('私钥路径：{v0}', v0=self.sess['pem_path'])).classes("text-xs kd-mut")
            with ui.row().classes("gap-2"):
                ui.button(t('测试连接'), icon="wifi_tethering", on_click=self.test_conn).props("outline")
                ui.button(t('解绑并清除本机私钥'), icon="delete_forever",
                          on_click=self.do_unbind).props("outline color=negative")
        ui.separator()

        with ui.column().classes("w-full max-w-[760px] gap-2"):
            ui.label(t('重新绑定私钥')).classes("kd-section")
            self.pem_name2 = ui.label(t('未选择文件')).classes("text-xs kd-mut")
            ui.upload(label=t('上传新的 PEM'), auto_upload=True, max_file_size=2_000_000,
                      on_upload=self.on_pem_upload2).props("accept=.pem,.key,.txt flat bordered")
            self.key_input2 = ui.input("API Key ID").classes("w-full").props("dense outlined")
            ui.label(t('连接环境：生产环境')).classes("text-xs kd-mut")
            ui.button(t('保存并连接'), icon="save", on_click=self.do_rebind).props("unelevated")
        ui.separator()

        with ui.column().classes("w-full max-w-[760px] gap-2"):
            ui.label(t('网络代理（SOCKS5）')).classes("kd-section")
            self.build_proxy_box()

    def build_user_management(self) -> None:
        with ui.column().classes("w-full max-w-[760px] gap-2"):
            ui.label(t('账户')).classes("kd-section")
            ui.label(t('非管理员账户只能访问「概览」。')) \
                .classes("text-xs kd-mut")
            self.user_list = ui.column().classes("w-full gap-0")
            self._render_users()
            with ui.row().classes("items-end gap-2 pt-2"):
                self.nu_name = ui.input(t('用户名')).classes("w-40").props("dense outlined")
                self.nu_pass = ui.input(t('密码'), password=True,
                                        password_toggle_button=True) \
                    .classes("w-40").props("dense outlined")
                self.nu_role = ui.select({"viewer": t('只读'), "admin": t('管理员')},
                                         value="viewer", label=t('角色')).classes("w-36") \
                    .props("dense outlined")
                ui.button(t('添加用户'), icon="person_add", on_click=self.do_add_user) \
                    .props("dense")

    # ---------- 用户管理 ----------
    def _render_users(self) -> None:
        self.user_list.clear()
        with self.user_list:
            for u in store.load_users():
                with ui.row().classes("w-full items-center gap-3 py-2") \
                        .style("border-bottom:1px solid var(--kd-line)"):
                    ui.label(u["username"]).classes("text-sm font-mono")
                    ui.label(t('管理员') if u["role"] == "admin" else t('只读')) \
                        .classes("text-xs kd-mut")
                    ui.space()
                    ui.button(icon="key",
                              on_click=lambda n=u["username"]: asyncio.create_task(
                                  self.do_reset_pw(n))) \
                        .props("flat dense round size=sm").tooltip(t('重置密码'))
                    ui.button(icon="delete",
                              on_click=lambda n=u["username"]: asyncio.create_task(
                                  self.do_delete_user(n))) \
                        .props("flat dense round size=sm color=negative").tooltip(t('删除用户'))

    async def do_add_user(self) -> None:
        name = (self.nu_name.value or "").strip()
        users = store.load_users()
        if any(u["username"] == name for u in users):
            safe_notify(t('用户名已存在'), type="negative")
            return
        users.append({"username": name, "password": self.nu_pass.value or "",
                      "role": self.nu_role.value or "viewer"})
        try:
            store.save_users(users)
        except ValueError as ex:
            safe_notify(str(ex), type="negative")
            return
        safe_notify(t('已添加用户 {v0}', v0=name), type="positive")
        self.settings_tab = "用户管理"
        self.show_page(PAGE_SET)

    async def do_delete_user(self, name: str) -> None:
        if not await self.confirm(t('删除用户 {v0}？', v0=name)):
            return
        users = [u for u in store.load_users() if u["username"] != name]
        try:
            store.save_users(users)
        except ValueError as ex:
            safe_notify(str(ex), type="negative")
            return
        if name == self.user:
            self.authed, self.current_user, self.user = False, None, ""
            self.api, self.sess = None, None
            self.rebuild()
            return
        safe_notify(t('已删除用户 {v0}', v0=name), type="positive")
        self.settings_tab = "用户管理"
        self.show_page(PAGE_SET)

    async def do_reset_pw(self, name: str) -> None:
        pwd = await self.prompt_text(t('重置 {v0} 的密码', v0=name))
        if not pwd:
            return
        users = store.load_users()
        for u in users:
            if u["username"] == name:
                u["password"] = pwd
        try:
            store.save_users(users)
        except ValueError as ex:
            safe_notify(str(ex), type="negative")
            return
        safe_notify(t('已重置 {v0} 的密码', v0=name), type="positive")

    # ---------- 代理配置 ----------
    def build_proxy_box(self) -> None:
        p = self.proxy_cfg
        with ui.column().classes("w-full gap-2"):
            self.px_enabled = ui.switch(t('启用 SOCKS5 代理'), value=bool(p.get("enabled")))
            ui.label(t('启用后，访问 Kalshi 生产官方接口全部经该代理，域名由代理端解析（socks5h）。')).classes("text-xs kd-mut")
            with ui.row().classes("gap-2"):
                self.px_host = ui.input(t('代理地址'), value=p.get("host") or "127.0.0.1") \
                    .classes("w-44").props("dense outlined")
                self.px_port = ui.number(t('端口'), value=int(p.get("port") or 1080),
                                         min=1, max=65535, precision=0).classes("w-28")
            with ui.row().classes("gap-2"):
                self.px_user = ui.input(t('用户名（可空）'), value=p.get("username") or "") \
                    .classes("w-40").props("dense outlined")
                self.px_pass = ui.input(t('密码（可空）'), value=p.get("password") or "",
                                        password=True, password_toggle_button=True) \
                    .classes("w-40").props("dense outlined")
            with ui.row().classes("w-full items-center gap-2"):
                ui.button(t('保存并测试'), icon="network_check",
                          on_click=self.save_proxy_and_test).props("unelevated dense")
                self.px_status = ui.label(self._proxy_status_text(p)).classes("text-xs kd-mut")

    @staticmethod
    def _proxy_status_text(p: dict) -> str:
        url = store.proxy_url(p)
        return t('当前生效：{v0}', v0=url) if url else t('当前：直连（未启用代理）')

    @staticmethod
    def _probe_proxy(base_url: str, proxy: str) -> str:
        """用一次公开行情请求验证代理链路（401 等状态码也算连通）。"""
        import requests
        r = requests.get(f"{base_url}/markets", params={"limit": 1},
                         proxies={"http": proxy, "https": proxy}, timeout=15)
        return t('HTTP {v0}，返回 {v1} 字节', v0=r.status_code, v1=len(r.content))

    async def save_proxy_and_test(self) -> None:
        try:
            self.proxy_cfg = store.save_proxy({
                "enabled": bool(self.px_enabled.value),
                "host": self.px_host.value,
                "port": self.px_port.value,
                "username": self.px_user.value,
                "password": self.px_pass.value,
            })
        except ValueError as ex:
            safe_notify(str(ex), type="negative")
            return
        self.px_status.set_text(self._proxy_status_text(self.proxy_cfg))
        url = store.proxy_url(self.proxy_cfg)
        if not url:
            if self.api and self.sess:
                self.api = self._new_api(self.sess["key_id"], self.sess["pem_path"],
                                         self.sess["env"])
            safe_notify(t('已保存：未启用代理，改为直连'), type="positive")
            return
        base = ENDPOINTS["prod"]
        try:
            msg = await run.io_bound(self._probe_proxy, base, url)
        except Exception as ex:
            safe_notify(t('代理测试失败：{v0}', v0=ex), type="negative")
            return
        safe_notify(t('代理可用（{v0}）', v0=msg), type="positive")
        if self.api and self.sess:
            try:
                api = self._new_api(self.sess["key_id"], self.sess["pem_path"], self.sess["env"])
                await run.io_bound(api.balance)
            except Exception as ex:
                safe_notify(t('代理切换后连接失败：{v0}', v0=ex), type="negative")
                return
            self.api = api
            await self.refresh_all(manual=True)
            safe_notify(t('已切换代理并重新连接成功'), type="positive")

    async def on_pem_upload2(self, e: events.UploadEventArguments) -> None:
        data = await e.file.read()
        try:
            text = store.normalize_pem(data)
        except Exception as ex:
            safe_notify(t('PEM 解析失败：{v0}', v0=ex), type="negative")
            return
        self._pem_text = text
        self.pem_name2.set_text(t('已选择：{v0}', v0=e.file.name))
        safe_notify(t('私钥已载入'), type="positive")

    async def do_rebind(self) -> None:
        await self._connect((self.key_input2.value or "").strip(), "prod")

    async def test_conn(self) -> None:
        try:
            bal = await run.io_bound(self.api.balance)
            safe_notify(t('连接正常，可用余额 {v0}', v0=usd(bal['available'])), type="positive")
        except Exception as ex:
            safe_notify(t('连接失败：{v0}', v0=ex), type="negative")

    def on_language_change(self, e) -> None:
        if e.value not in ("en", "zh") or e.value == get_lang():
            return
        set_lang(e.value)
        self.rebuild()
        self.notify(t("语言已切换"), type="positive")

    async def do_save_interval(self) -> None:
        try:
            value = store.save_refresh_interval(int(self.ri_input.value or 0))
        except (TypeError, ValueError) as ex:
            safe_notify(t('保存失败：{v0}', v0=ex), type="negative")
            return
        self.refresh_interval = value
        if self.timer:
            self.timer.interval = value
        if hasattr(self, "interval_label"):
            self.interval_label.set_text(t('每 {v0} 秒', v0=value))
        safe_notify(t('自动刷新间隔已设为 {v0} 秒', v0=value), type="positive")

    async def do_unbind(self) -> None:
        if not await self.confirm(t('确定解除绑定？本机保存的私钥文件将被删除。')):
            return
        store.clear_session()
        self.api, self.sess = None, None
        self.state = {"balance": {}, "positions": [], "orders": [], "fills": [], "subs": []}
        safe_notify(t('已解绑并清除本地私钥'), type="positive")
        self.rebuild()

    async def do_logout(self) -> None:
        if not await self.confirm(t('退出工作台？Kalshi 私钥与本地数据仍保留在本机。')):
            return
        self.authed, self.user = False, ""
        self.current_user = None
        self.page = PAGE_OVER
        self.api, self.sess = None, None
        try:
            app.storage.user.pop("kd_user", None)
        except Exception:
            pass
        self.rebuild()

    # ================= 数据刷新 =================
    async def tick(self) -> None:
        if not (self.api and self.auto and not self.busy):
            return
        if time.time() < self.cooldown:
            return
        await self.refresh_all()

    def notify(self, message: str, type: str = "info") -> None:
        """后台任务里也能安全使用的通知（显式进入页面根容器）。"""
        if not self._alive("root"):
            return
        try:
            with self.root:
                safe_notify(message, type=type)
        except Exception:
            pass

    @staticmethod
    def _busy_run(btn, coro):
        """包装一个 async 可调用：btn 在 coro 运行期间被 disable，
        无论正常结束、早退或抛异常都用 try/finally 恢复。返回一个可直接传给 ui.button(on_click=) 的 async handler。"""
        async def _h():
            btn.disable()
            try:
                await coro()
            finally:
                btn.enable()
        return _h

    def _api_btn(self, *args, coro, **props):
        """创建一个自带 API 防重入保护的按钮。

        用法：self._api_btn("提交", coro=self.submit_trade, icon="send").props("unelevated")
        其中 coro 是一个无参数 async 可调用；如需捕获变量，传 lambda 即可：
            coro=lambda: self.cancel_order(o)
        """
        btn = ui.button(*args, **props)
        btn.on_click(self._busy_run(btn, coro))
        return btn

    # ==== CF Benchmarks：symbol → CF indexId 映射 ====
    # 命名以 Kalshi event 的 settlement_sources 为准（可从
    # https://www.cfbenchmarks.com/data/indices/<CODE> 反查）：
    #   KXBTCD → BRTI（Bitcoin Real Time Index，注意不是 BTCUSD_RTI）
    #   KXETHD → ETHUSD_RTI，KXXRP → XRPUSD_RTI，KXDOGE → DOGEUSD_RTI
    _CF_MAP: dict[str, str] = {
        "BTC": "BRTI", "ETH": "ETHUSD_RTI", "SOL": "SOLUSD_RTI",
        "XRP": "XRPUSD_RTI", "ADA": "ADAUSD_RTI", "BNB": "BNBUSD_RTI",
        "AVAX": "AVAXUSD_RTI", "DOGE": "DOGEUSD_RTI", "LINK": "LINKUSD_RTI",
        "ARB": "ARBUSD_RTI", "OP": "OPUSD_RTI", "MATIC": "MATICUSD_RTI",
        "LTC": "LTCUSD_RTI", "BCH": "BCHUSD_RTI", "XLM": "XLMUSD_RTI",
        "UNI": "UNIUSD_RTI", "AAVE": "AAVEUSD_RTI", "SUI": "SUIUSD_RTI",
    }
    # CF indexId 是 BRTI 这类代号时，反向展示用该 symbol
    _CF_REVERSE = {"BRTI": "BTC"}

    @classmethod
    def _cf_sym_label(cls, idx_id: str) -> str:
        """indexId → 展示用币种名：BRTI→BTC、ETHUSD_RTI→ETH。"""
        if idx_id in cls._CF_REVERSE:
            return cls._CF_REVERSE[idx_id]
        return idx_id.replace("USD_RTI", "").replace("USD_RR", "")

    @classmethod
    def _cf_symbol_from_ticker(cls, ticker: str) -> Optional[str]:
        """从 Kalshi ticker 里提取 CF 标的 symbol。

        不能直接用 KX([A-Z]+) 贪婪正则——KXBNBMAXY 会吃成 BNBMAXY、KXSOLPERP 会吃成
        SOLPERP，都匹配不上。改为三级判定：
        1) 按 "-" 分段，第 2 段精确等于 symbol（KXBNBMAXY-BNB-26DEC31-67000 → BNB）
        2) 首段去掉 KX 后精确等于 symbol（KXBTC-LOW-2026 → BTC）
        3) 首段以 symbol 为前缀，按 symbol 长度降序匹配（KXETH15M-... → ETH）
        """
        if not ticker.startswith("KX"):
            return None
        parts = ticker.split("-")
        head = parts[0][2:]          # 去掉 KX 前缀
        # 1) 第二段精确匹配（最可靠：KXSYMBOLMAXY-SYMBOL-...）
        if len(parts) >= 2 and parts[1] in cls._CF_MAP:
            return parts[1]
        # 2) 首段精确匹配
        if head in cls._CF_MAP:
            return head
        # 3) 前缀匹配，长 symbol 优先，避免 BNB 抢在 BNBXXX 之前
        for sym in sorted(cls._CF_MAP, key=len, reverse=True):
            if head.startswith(sym):
                return sym
        return None

    @classmethod
    def cf_index_id_for_ticker(cls, ticker: str) -> Optional[str]:
        """给定 Kalshi market ticker，返回对应的 CF Benchmarks indexId（如果是 CF 标的）。"""
        sym = cls._cf_symbol_from_ticker(ticker)
        return cls._CF_MAP.get(sym) if sym else None

    # 固定采集的核心币种：不依赖 Kalshi 当前是否有对应活跃市场，
    # 否则一旦 crypto 市场空窗就完全采不到数据、曲线永远建立不起来。
    _CF_CORE_SYMBOLS = ("BTC", "ETH", "SOL", "XRP", "DOGE")

    async def _cf_discover(self, force: bool = False) -> None:
        """确定要采集的 CF indexId 集合。

        来源优先级：
        1) Kalshi 活跃 crypto event 的 settlement_sources（最权威，
           里面直接写着 https://www.cfbenchmarks.com/data/indices/BRTI）
        2) 固定核心币种兜底（避免 crypto 市场空窗时完全无数据）
        每 10 分钟重算一次（或 force=True 立即）。
        """
        now = time.time()
        if not force and (now - self._cf_last_discovery) < 600:
            return
        ids = {self._CF_MAP[s] for s in self._CF_CORE_SYMBOLS if s in self._CF_MAP}
        import re as _re
        # 从活跃 crypto event 的结算源提取真实指数代号
        try:
            d = await run.io_bound(self.api.cli.request, "GET", "/events",
                                   {"status": "open", "limit": 200})
            for e in (d.get("events") or []):
                if (e.get("category") or "").lower() != "crypto":
                    continue
                for s in (e.get("settlement_sources") or []):
                    m = _re.search(r"/indices/([A-Za-z0-9_]+)", s.get("url") or "")
                    if m:
                        ids.add(m.group(1))
        except Exception:
            pass
        # 再从活跃市场 ticker 反推（覆盖非 crypto 分类但结算用 CF 的情况）
        try:
            d = await run.io_bound(self.api.cli.request, "GET", "/markets",
                                   {"status": "open", "limit": 200})
            for m in (d.get("markets") or []):
                if m.get("status") != "active":
                    continue
                idx = self.cf_index_id_for_ticker(m.get("ticker", ""))
                if idx:
                    ids.add(idx)
        except Exception:
            pass
        self._cf_index_ids = ids
        self._cf_last_discovery = now

    async def _cf_fetch_and_persist(self, force: bool = False) -> None:
        """拉取当前已发现的所有 CF indexId 的值 → 落 DuckDB → 更新内存快照。

        优先尝试 cf_summaries 批量（一次 N 个），失败回退逐个 cf_values。
        转发层不可用时熔断 10 分钟，避免每轮自动刷新都白等超时。
        """
        if not self._cf_index_ids or not self.api:
            return
        if not force and time.time() < self._cf_fail_until:
            return
        # 实时值走 WS 推送，这里只是兜底：60 秒一轮的自动刷新没必要每轮都回源，
        # 批量端点不可用时还会退化成「每个指数一次请求」，指数多时很吃限流额度。
        if not force and (time.time() - self._cf_last_fetch) < 300:
            return
        ids = sorted(self._cf_index_ids)
        rows: list[dict] = []
        # 先试批量
        summaries = await run.io_bound(self.api.cf_summaries, ids)
        if summaries:
            rows.extend(summaries)
        else:
            # 回退：逐个拉
            for idx in ids:
                r = await run.io_bound(self.api.cf_values, idx)
                if r:
                    rows.append(r)
        if not rows:
            self._cf_fail_until = time.time() + 600   # 熔断 10 分钟
            # 记录具体失败原因，便于 UI 显示（503 / 结构不识别 / 网络）
            try:
                _ok, msg = await run.io_bound(self.api.cf_probe, ids[0])
                self._cf_last_error = msg
            except Exception as ex:
                self._cf_last_error = str(ex)[:160]
            return
        self._cf_last_error = ""
        self._cf_fail_until = 0.0
        self._cf_last_fetch = time.time()
        try:
            await run.io_bound(db.save_cfb_ticks, self.api.env, rows)
        except Exception:
            pass
        # 更新内存快照
        latest = await run.io_bound(db.cfb_latest, self.api.env, list(ids))
        self.cfb_latest.update(latest)

    async def refresh_cf(self) -> None:
        """手动刷新 CF 价格（概览页刷新按钮），绕过熔断。"""
        if not self.api:
            return
        await self._cf_discover(force=True)
        await self._ensure_cfb_sub()
        await self._cf_fetch_and_persist(force=True)
        self.render_cf_overview()

    # ---------- CFB WebSocket 实时订阅 ----------
    def _cfb_subscriber(self) -> ws.CfbSubscriber:
        return ws.get_cfb_subscriber(
            self.sess["key_id"], self.sess["pem_path"], self.api.env,
            proxy=store.proxy_url(self.proxy_cfg))

    async def _ensure_cfb_sub(self) -> None:
        """把已发现的 index 列表同步给订阅器并启动（幂等）。"""
        if not (self.api and self.sess) or not self._cf_index_ids:
            return
        sub = self._cfb_subscriber()
        await sub.set_indices(sorted(self._cf_index_ids))
        await sub.start()

    async def start_cfb(self) -> None:
        if not (self.api and self.sess):
            return
        await self._cf_discover(force=True)
        await self._ensure_cfb_sub()
        self.notify(t('CFB 实时订阅已启动（{v0} 个指数）', v0=len(self._cf_index_ids)),
                    type="info")
        await self.refresh_cf_live()

    async def stop_cfb(self) -> None:
        if not (self.api and self.sess):
            return
        await self._cfb_subscriber().stop()
        self.notify(t('CFB 实时订阅已停止'), type="info")
        await self.refresh_cf_live()

    async def refresh_cf_live(self) -> None:
        """2 秒一次：把 WS 最新值合并进快照并重绘行情条。"""
        if not (self.api and self.sess and self._el("cf_row")):
            return
        snap = self._cfb_subscriber().snapshot()
        if el := self._el("cf_ws_status"):
            if snap["running"]:
                st = {"connected": t('已连接'), "connecting": t('连接中'),
                      "error": t('连接异常')}.get(snap["status"], snap["status"])
                text = t('实时订阅：{v0} · {v1} 指数', v0=st, v1=len(snap['indices']))
                if snap["last_error"]:
                    text += f" · {snap['last_error'][:40]}"
                el.set_text(text)
            else:
                el.set_text(t('实时订阅未启动'))
        if snap["msg_count"] == self._cf_live_seq:
            return
        self._cf_live_seq = snap["msg_count"]
        for idx, rec in snap["latest"].items():
            ts = rec.get("ts")
            self.cfb_latest[idx] = {
                "value": rec.get("value"),
                "ingested_at": datetime.fromtimestamp(ts) if ts else None,
            }
        self.render_cf_overview()

    def render_cf_overview(self) -> None:
        """概览页 CF 行情条：每个采集中的币种一张卡片。"""
        row = self._el("cf_row")
        if not row:
            return
        ids = sorted(self._cf_index_ids) or [
            self._CF_MAP[s] for s in self._CF_CORE_SYMBOLS if s in self._CF_MAP]
        snap = self.cfb_latest or {}
        ws_live = bool(self.api and self.sess
                       and self._cfb_subscriber().status == "connected")
        row.clear()
        with row:
            live = [i for i in ids if (snap.get(i) or {}).get("value") is not None]
            if not live:
                if lbl := self._el("cf_src_label"):
                    lbl.set_text(t('数据源：CFB WebSocket · 等待数据') if ws_live else
                                 t('数据源：Kalshi 转发 · 当前不可用'))
                reason = self._cf_last_error or t('尚未拉取')
                ui.label(t('等待数据 —— CFB 实时订阅与 Kalshi 转发均未返回，恢复后此处自动填充')).classes("text-xs kd-mut")
                ui.label(t('原因：{v0}', v0=reason)).classes("text-xs kd-mut font-mono")
                return
            if lbl := self._el("cf_src_label"):
                lbl.set_text(t('数据源：CFB WebSocket 实时 + Kalshi 转发兜底')
                             if ws_live else t('数据源：Kalshi 转发'))
            for idx in ids:
                rec = snap.get(idx) or {}
                sym = self._cf_sym_label(idx)
                val = rec.get("value")
                with ui.column().classes("kd-metric gap-0 min-w-[130px]"):
                    ui.label(f"{sym} / USD").classes("kd-metric-label")
                    if val is None:
                        ui.label("—").classes("kd-metric-value")
                        ui.label(t('待采集')).classes("kd-metric-sub")
                    else:
                        ui.label(f"${val:,.2f}").classes("kd-metric-value")
                        ts = rec.get("ingested_at")
                        stamp = ts.strftime("%H:%M:%S") if hasattr(ts, "strftime") else "—"
                        ui.label(t('更新 {v0}', v0=stamp)).classes("kd-metric-sub")

    async def refresh_all(self, manual: bool = False) -> None:
        if not self.api or self.busy:
            return
        self.busy = True
        try:
            async def staggered(delay, fn, *args):
                """错开启动，避免一秒钟内并发发出十多个请求触发 Kalshi 限流。"""
                if delay:
                    await asyncio.sleep(delay)
                return await run.io_bound(fn, *args)

            order_status = self.status_filter
            order_ticker = self.orders_ticker or None
            order_min_ts = None
            if order_status != "resting":
                watermark_status = (None if order_status in (None, "all")
                                    else order_status)
                last_ts = await run.io_bound(
                    db.last_order_ts, self.api.env, watermark_status, order_ticker)
                order_min_ts = last_ts - 60 if last_ts else None
            jobs = [
                staggered(0.0, self.api.balance),
                staggered(0.25, self.api.positions),
                # None = 完整翻页；有水位时增量通常只有一页，首次才同步全部历史。
                staggered(0.5, self.api.orders, order_status, order_ticker,
                          None, None, order_min_ts),
                staggered(0.75, self.api.subaccount_balances),
            ]
            with_fills = manual or self.ticks % 2 == 0
            if with_fills:
                jobs.append(staggered(1.0, self.api.fills,
                                      self.fills_ticker or None, self.fills_days))
            results = await asyncio.gather(*jobs, return_exceptions=True)

            errs = []
            loaded = {}

            def take(i: int, key: str) -> bool:
                r = results[i]
                if isinstance(r, Exception):
                    errs.append(f"{key}: {r}")
                    return False
                loaded[key] = r
                return True

            take(0, "balance")
            take(1, "positions")
            take(2, "orders")
            take(3, "subs")
            if with_fills:
                take(4, "fills")

            env, key_id = self.api.env, self.sess["key_id"]
            # 先增量落库，再从本地库读取渲染
            try:
                await run.io_bound(db.persist, env, key_id, **loaded)
            except Exception as ex:
                errs.append(t('本地库写入失败: {v0}', v0=ex))
            # ==== CF Benchmarks 刷新 ====
            try:
                await self._cf_discover()     # 10min 一次，自动跳过
                await self._ensure_cfb_sub()  # 启动/同步 CFB 实时订阅（幂等）
                await self._cf_fetch_and_persist()
                self.render_cf_overview()
            except Exception as ex:
                errs.append(t('CF Benchmarks 刷新失败: {v0}', v0=ex))
            # =============================
            try:
                state = await run.io_bound(
                    db.load_state, env, key_id, self.status_filter,
                    self.orders_ticker or None, self.fills_ticker or None,
                    self.fills_days, with_fills)
            except Exception as ex:
                errs.append(t('本地库读取失败: {v0}', v0=ex))
                state = {}
            if state:
                self.state.update(state)
                if "balance" in loaded:
                    self.render_balance()
                if "positions" in loaded:
                    await self._sync_cid_map()
                    self.render_positions()
                if "orders" in loaded:
                    self.render_orders()
                if "subs" in loaded:
                    self.render_subs()
                if with_fills and "fills" in loaded:
                    self.render_fills()

            self.ticks += 1
            limited = any("429" in e for e in errs)
            if limited:
                self.cooldown = time.time() + 10
            if errs:
                if lbl := self._el("updated_label"):
                    lbl.set_text(t('触发限流，10 秒后恢复') if limited else t('部分同步失败'))
                if manual:
                    self.notify(errs[0], type="negative")
            else:
                if lbl := self._el("updated_label"):
                    lbl.set_text(t('已同步 {v0}', v0=datetime.now().strftime('%H:%M:%S')))
        finally:
            self.busy = False

    async def refresh_orders(self) -> None:
        """刷新订单：分层增量拉取 → 落库 → 渲染。带重入保护 + loading 视觉。

        分层策略（避免 min_ts 漏掉 resting 订单的状态变更）：
          1) resting 订单：完整拉取（数量少、状态会变，必须全量）
          2) executed / canceled / 全部：按各自水位增量拉，并完整翻到 cursor 结束
        """
        if not self.api:
            return
        # 立即显示 loading（即使后面要排队等锁），保证切换有即时反馈
        self._orders_busy = True
        self._orders_pending += 1
        self._orders_busy_label(True)
        try:
          async with self._orders_lock:      # 串行化：多次快速切换会排队执行
            env = self.api.env
            ticker = self.orders_ticker or None
            # 锁内读取，保证用的是最新选中的状态
            status = self.status_filter
            all_rows: list = []
            resting_ok = False

            # === 1) resting 订单：API 是唯一权威来源（过期订单不应出现）===
            try:
                resting = await run.io_bound(self.api.orders, "resting", ticker, None, None)
                all_rows.extend(resting)
                await run.io_bound(db.save_orders, env, resting)
                # 用权威快照校正本地陈旧的 resting（到期/撤单但未在增量窗口内）
                keep = [o["order_id"] for o in resting if o.get("order_id")]
                await run.io_bound(db.reconcile_resting, env, keep, ticker)
                resting_ok = True
            except Exception:
                pass

            # === 2) 再按用户选中的状态增量拉 ===
            # 挂单筛选下也要拉「最近一小时」的历史：IOC 未成交的订单会被即时撤销，
            # 只查 resting 会导致刚下的单在「挂单/持仓」里都看不到。
            if status == "resting":
                hist_status, hist_min_ts = None, int(time.time() - 3600)
            else:
                # 各状态/ticker 独立水位，减 60s 重叠窗口防边界丢失。
                hist_status = None if status in (None, "all") else status
                last_ts = await run.io_bound(
                    db.last_order_ts, env, hist_status, ticker)
                hist_min_ts = (last_ts - 60) if last_ts else None
            hist = await run.io_bound(
                self.api.orders, hist_status, ticker, None, None, hist_min_ts)
            all_rows.extend(hist)

            # === 3) 拉最近结算记录（供视图判定赢/输）===
            try:
                settle_rows = await run.io_bound(self.api.settlements, None, 200)
                if settle_rows:
                    await run.io_bound(db.save_settlements, env, settle_rows)
            except Exception:
                pass

            # === 4) 落库 + 渲染 ===
            if all_rows:
                await run.io_bound(db.save_orders, env, all_rows)
            if status == "resting" and not resting_ok:
                self.notify(t('在挂订单同步失败，当前显示本地缓存'), type="warning")
            # 用锁内读到的 status 查询，避免中途切换导致读错筛选
            self.state["orders"] = await run.io_bound(
                db.orders, env, status, ticker)
            self.render_orders()
        except Exception as ex:
            self.notify(t('订单查询失败：{v0}', v0=ex), type="negative")
        finally:
            # 计数归零才关 loading：多次切换排队时保持遮罩直到最后一个完成
            self._orders_pending = max(0, self._orders_pending - 1)
            if self._orders_pending == 0:
                self._orders_busy = False
                self._orders_busy_label(False)

    async def refresh_positions(self) -> None:
        """持仓：API 拉最新全量 → 落库（不在快照里的会被删除）→ 渲染。
        带重入保护 + 表格 loading。持仓必须每次取最新，本地库只作缓存。"""
        if not self.api or self._pos_busy:
            return
        self._pos_busy = True
        self._table_loading("pos_table", True)
        try:
            env = self.api.env
            rows = await run.io_bound(self.api.positions)
            await run.io_bound(db.save_positions, env, rows)
            self.state["positions"] = await run.io_bound(db.positions, env)
            await self._sync_cid_map()
            self.render_positions()
        except Exception as ex:
            self.notify(t('持仓刷新失败：{v0}', v0=ex), type="negative")
        finally:
            self._pos_busy = False
            self._table_loading("pos_table", False)

    def _table_loading(self, attr: str, on: bool) -> None:
        """给表格加/去 Quasar loading 遮罩（后台/切页时使用）。"""
        if tbl := self._el(attr):
            try:
                tbl.props(f"loading={'true' if on else 'false'}")
            except Exception:
                pass

    async def refresh_fills(self) -> None:
        """刷新成交：增量拉取 → 落库 → 渲染。带重入保护 + loading。"""
        if not self.api or self._fills_busy:
            return
        self._fills_busy = True
        self._fills_busy_label(True)
        try:
            env = self.api.env
            last_ts = await run.io_bound(db.last_fill_ts, env)
            min_ts = (last_ts - 60) if last_ts else None
            rows = await run.io_bound(
                self.api.fills, self.fills_ticker or None, self.fills_days,
                3, min_ts)
            await run.io_bound(db.save_fills, env, rows)
            self.state["fills"] = await run.io_bound(
                db.fills, env, self.fills_ticker or None, self.fills_days)
            self.render_fills()
        except Exception as ex:
            self.notify(t('成交查询失败：{v0}', v0=ex), type="negative")
        finally:
            self._fills_busy = False
            self._fills_busy_label(False)

    def _orders_busy_label(self, on: bool) -> None:
        """订单页同步中的视觉反馈：禁用状态切换 + 转圈加载条 + 表格遮罩。"""
        if lbl := getattr(self, "_orders_sync_label", None):
            try:
                lbl.set_text(t('同步中…') if on else "")
            except Exception:
                pass
        # 同步期间禁用 全部/在挂/已成交/已撤 切换，防止重复触发
        if tg := self._el("status_toggle"):
            try:
                if on:
                    tg.disable()
                else:
                    tg.enable()
            except Exception:
                pass
        # 转圈加载条
        sp = getattr(self, "_orders_spinner", None)
        if sp is not None:
            try:
                if not sp.is_deleted:
                    sp.set_visibility(on)
            except Exception:
                pass
        self._table_loading("order_table", on)

    def _fills_busy_label(self, on: bool) -> None:
        """成交页同步中的视觉反馈。"""
        self._table_loading("fill_table", on)

    async def refresh_transfers(self) -> None:
        if not self.api:
            return
        self._table_loading("tr_table", True)
        try:
            rows = await run.io_bound(self.api.subaccount_transfers, 50)
            await run.io_bound(db.save_transfers, self.api.env, rows)
            stored = await run.io_bound(db.transfers, self.api.env, 50)
            items = [{
                "id": r.get("transfer_id") or f"sub-{i}",
                "ts": r.get("created_ts"),
                "type": t('子账户'),
                "amount": usd(r.get("amount")),
                "frm": str(r.get("from_subaccount")),
                "to": str(r.get("to_subaccount")),
            } for i, r in enumerate(stored)]
            # 跨 shard 转账不在 subaccounts/transfers 里，必须单独查这个端点
            try:
                xrows = await run.io_bound(self.api.intra_exchange_transfers, 50)
            except Exception:
                xrows = []
            for i, r in enumerate(xrows):
                status = (r.get("status") or "").lower()
                items.append({
                    "id": r.get("transfer_id") or f"x-{i}",
                    "ts": r.get("created_ts"),
                    "type": t('跨 shard') if status in ("", "complete", "completed")
                    else t('跨 shard（{v0}）', v0=status),
                    "amount": usd(r.get("amount")),
                    "frm": f"shard {r.get('from_shard')}",
                    "to": f"shard {r.get('to_shard')}",
                })
            items.sort(key=lambda x: float(x.get("ts") or 0), reverse=True)
            table = self._el("tr_table")
            if not table:
                return
            table.rows = [{
                "id": it["id"],
                "time": fmt_ts(it["ts"]),
                "type": it["type"],
                "amount": it["amount"],
                "from": it["frm"],
                "to": it["to"],
            } for it in items[:50]]
            table.update()
        except Exception as ex:
            self.notify(t('转账记录查询失败：{v0}', v0=ex), type="negative")
        finally:
            self._table_loading("tr_table", False)

    # ================= 渲染 =================
    def render_balance(self) -> None:
        b = self.state.get("balance") or {}
        if c_avail := self._el("c_avail"):
            c_avail.set_text(usd(b.get("available")))
            if c_avail_ts := self._el("c_avail_ts"):
                c_avail_ts.set_text(
                    t('本地库同步于 {v0}', v0=fmt_ts(b.get('synced_at'))) if b.get("synced_at")
                    else t('尚无本地快照'))
        if lbl := self._el("updated_label"):
            lbl.set_text(
                t('本地快照 · {v0}', v0=fmt_ts(b.get('synced_at'))) if b.get("synced_at")
                else t('本地快照'))
        pos = self.state.get("positions") or []
        expo = sum(p.get("exposure") or 0 for p in pos)
        pnl = sum(p.get("realized_pnl") or 0 for p in pos)
        if c_expo := self._el("c_expo"):
            c_expo.set_text(usd(expo))
            if c_pnl := self._el("c_pnl"):
                c_pnl.set_text(usd(pnl, signed=True))
            resting = sum(1 for o in (self.state.get("orders") or [])
                          if (o.get("status") == "resting"))
            if c_rest := self._el("c_rest"):
                c_rest.set_text(str(resting))
            if c_subs := self._el("c_subs"):
                c_subs.set_text(str(len(self.state.get("subs") or [])))

        if table := self._el("shard_table"):
            shards = b.get("shards") or []
            total = sum(s.get("balance") or 0 for s in shards)
            table.rows = [{
                "id": str(s.get("exchange_index")),
                "shard": str(s.get("exchange_index")),
                "balance": usd(s.get("balance")),
                "pct": f"{(s.get('balance') or 0) / total * 100:.1f}%" if total else "—",
            } for s in shards]
            table.update()
        # 跨 shard 转账表单旁显示各分片当前余额，避免转到没有资金的分片
        if hint := self._el("x_bal_hint"):
            shards = b.get("shards") or []
            hint.set_text(t('各分片余额：') + "  ".join(
                f"shard {s.get('exchange_index')} {usd(s.get('balance'))}"
                for s in shards) if shards else t('各分片余额：—'))

    def render_subs(self) -> None:
        subs = self.state.get("subs") or []
        rows = [{
            "id": f"{s.get('exchange_index')}-{s.get('subaccount')}",
            "shard": "—" if s.get("exchange_index") is None else str(s.get("exchange_index")),
            "sub": "—" if s.get("subaccount") is None else str(s.get("subaccount")),
            "balance": usd(s.get("balance")),
            "updated": fmt_ts(s.get("updated_ts")),
        } for s in subs]
        if table := self._el("sub_table"):
            table.rows = rows
            table.update()
        if mini := self._el("sub_mini"):
            mini.rows = rows[:50]
            mini.update()
        if lbl := self._el("c_subs"):
            lbl.set_text(str(len(subs)))

    async def _sync_cid_map(self) -> None:
        """刷新持仓行 cid 列数据。读库必须走线程池，不能占住 UI 事件循环。"""
        if not self.api:
            return
        try:
            self._cid_map = await run.io_bound(db.latest_client_order_ids, self.api.env)
        except Exception:
            pass

    def render_positions(self) -> None:
        positions = self.state.get("positions") or []
        self.pos_by_ticker = {p["ticker"]: p for p in positions}
        cid_map = self._cid_map
        if table := self._el("pos_table"):
            table.rows = [{
                "id": p["ticker"],
                "ticker": p["ticker"],
                "side": "YES" if p["yes_qty"] > 0 else "NO",
                "qty": f"{int(p['yes_qty'] or p['no_qty'])}",
                "exposure": usd(p.get("exposure")),
                "pnl": usd(p.get("realized_pnl"), signed=True),
                "resting": str(p.get("resting") or 0),
                "shard": "—" if p.get("exchange_index") is None else str(p.get("exchange_index")),
                "cid": (cid_map.get(p["ticker"]) or "—")[:18],
            } for p in positions]
            table.update()
        if c_expo := self._el("c_expo"):
            c_expo.set_text(usd(sum(p.get("exposure") or 0 for p in positions)))
            if c_pnl := self._el("c_pnl"):
                c_pnl.set_text(
                    usd(sum(p.get("realized_pnl") or 0 for p in positions), signed=True))

    def render_orders(self) -> None:
        orders = self.state.get("orders") or []
        self.order_by_id = {o["order_id"]: o for o in orders if o.get("order_id")}
        if table := self._el("order_table"):
            table.rows = [{
                "id": o["order_id"],
                "time_utc": fmt_dt(o.get("created_utc") or o.get("created")),
                "time_et": fmt_dt(o.get("created_et")),
                "time_bj": fmt_dt(o.get("created_bj")),
                "ticker": o.get("ticker") or "",
                "side": t(o.get("side_txt") or ""),
                "price": usd(o.get("price")),
                "count": f"{(o.get('count') or 0):g}",
                "filled": f"{(o.get('filled') or 0):g}",
                "remaining": f"{(o.get('remaining') or 0):g}",
                "status": o.get("status") or "",
                "result": o.get("settle_result") or "",
                "shard": "—" if o.get("exchange_index") is None else str(o.get("exchange_index")),
            } for o in orders]
            table.update()
        if c_rest := self._el("c_rest"):
            c_rest.set_text(str(sum(1 for o in orders if o.get("status") == "resting")))

    def render_fills(self) -> None:
        fills = self.state.get("fills") or []
        table = self._el("fill_table")
        if not table:
            return
        table.rows = [{
            "id": f.get("fill_id") or f.get("trade_id") or f"f-{i}",
            "time": fmt_ts(f.get("created")),
            "ticker": f.get("ticker") or "",
            "action": t('买入') if f.get("action") == "buy" else (t('卖出') if f.get("action") == "sell" else "—"),
            "side": (f.get("side") or "—").upper(),
            "price": usd(f.get("price")),
            "count": f"{(f.get('count') or 0):g}",
            "role": "Taker" if f.get("is_taker") else "Maker",
            "order": (f.get("order_id") or "")[:18],
        } for i, f in enumerate(fills)]
        table.update()

    # ================= 下单 / 平仓 =================
    async def prompt_text(self, title: str) -> str:
        with self.root:
            d = ui.dialog()
            with d, ui.card().classes("w-[400px] gap-2"):
                ui.label(title).classes("font-semibold")
                inp = ui.input(t('新值')).classes("w-full").props("dense outlined")
                with ui.row().classes("w-full justify-end gap-2"):
                    ui.button(t('取消'), on_click=lambda: d.submit("")).props("flat")
                    ui.button(t('确定'), on_click=lambda: d.submit(inp.value or "")) \
                        .props("unelevated")
        value = await d
        d.delete()
        return str(value or "").strip()

    async def confirm(self, text: str) -> bool:
        with self.root:
            d = ui.dialog()
            with d, ui.card().classes("w-[440px] gap-2"):
                ui.label(t('请确认')).classes("font-semibold")
                ui.label(text).classes("text-sm whitespace-pre-line")
                with ui.row().classes("w-full justify-end gap-2"):
                    ui.button(t('取消'), on_click=lambda: d.submit(False)).props("flat")
                    ui.button(t('确认'), on_click=lambda: d.submit(True)) \
                        .props("unelevated color=negative")
        result = bool(await d)
        d.delete()
        return result

    async def open_trade(self, ticker: str = "", leg: Optional[str] = None,
                     qty: Optional[int] = None,
                     prefer_tif: str = "immediate_or_cancel",
                     momentum: bool = False) -> None:
        if not self.api:
            return
        if self._trade_opening:
            return
        self._trade_opening = True
        _t0 = time.perf_counter()
        try:
            self._stop_trade_chart()
            self.trade_dlg.clear()
            quote = None
            qerr = ""
            if ticker:
                try:
                    quote = await run.io_bound(self.api.quote, ticker)
                except Exception as ex:
                    qerr = t('行情获取失败：{v0}', v0=ex)
                if quote and quote.get("status") and quote["status"] not in ("active", None):
                    # 持仓对应市场已关闭/结算，禁止进入下单流程
                    self.notify(
                        t('市场 {v0} 当前状态：{v1}，不可下单', v0=ticker, v1=quote['status']),
                        type="warning")
                    return
            pos = self.pos_by_ticker.get(ticker)
            _t_quote = time.perf_counter()
            # 市场目录（series）几乎不变，按三级缓存取用：
            #   1) 本次会话已加载且环境未变 → 直接用内存
            #   2) 本地 DuckDB 缓存 → 读库（首次运行或换环境后）
            #   3) 都没有 → 全量拉 /series 并落库
            mem_hit = bool(self._catalog and self._catalog_env == self.api.env)
            catalog = (self._catalog if mem_hit else [])
            if not catalog:
                try:
                    catalog = await run.io_bound(db.series_catalog, self.api.env)
                except Exception as ex:
                    qerr = qerr or t('本地市场目录读取失败：{v0}', v0=ex)
                if not catalog:
                    try:
                        catalog = await run.io_bound(self.api.series_catalog)
                        await run.io_bound(db.save_series_catalog, self.api.env, catalog)
                    except Exception as ex:
                        qerr = qerr or t('市场目录获取失败：{v0}', v0=ex)
                self._catalog_env = self.api.env
            self._catalog = [s for s in catalog if _allowed_series(s)]
            _t_catalog = time.perf_counter()
            print(f"[open_trade] quote={_t_quote-_t0:.2f}s catalog={_t_catalog-_t_quote:.2f}s "
                  f"mem_hit={mem_hit} rows={len(self._catalog)}")
            cats = sorted({s["category"] for s in self._catalog})
            cat = "Crypto" if "Crypto" in cats else (cats[0] if cats else None)

            pre_series, pre_markets = None, []
            if ticker and quote and quote.get("event_ticker"):
                try:
                    pre_series = await run.io_bound(self.api.event_series,
                                                    quote["event_ticker"])
                    pre_markets = await run.io_bound(self.api.markets_by_series, pre_series)
                except Exception:
                    pre_series = None
            pre_item = next((s for s in self._catalog if s["ticker"] == pre_series), None)
            if pre_item:
                cat = pre_item["category"]
            freqs = self._freqs_for(cat)
            freq = freqs[0] if freqs else None
            if pre_item and pre_item["frequency"] in freqs:
                freq = pre_item["frequency"]
            series_opts = self._series_options(cat, freq)
            mk_options = {m["ticker"]: m["label"] for m in pre_markets} if pre_series else {}

            with self.trade_dlg, ui.card().classes("w-[820px] max-w-[96vw] gap-3"):
                with ui.row().classes("w-full items-center"):
                    ui.label(t('动量下单') if momentum else t('下单 / 平仓')) \
                        .classes("text-lg font-semibold")
                    if momentum:
                        ui.badge(t('手动选方向 · 实时取价 · 成交后立即止盈')) \
                            .props("color=positive flat").classes("text-[10px]")
                    ui.space()
                    ui.button(icon="close", on_click=self.trade_dlg.close).props("flat round dense")

                with ui.row().classes("w-full gap-3 items-end no-wrap"):
                    self.cat_select = ui.select(
                        {c: t(CATEGORY_CN.get(c, c)) for c in cats}, value=cat, label=t('分类')) \
                        .classes("w-48").props("dense outlined")
                    self.freq_select = ui.select(
                        {f: t(FREQ_CN.get(f, f)) for f in freqs}, value=freq, label=t('周期')) \
                        .classes("w-40").props("dense outlined")
                    self._api_btn(icon="refresh", coro=self.reload_catalog) \
                        .props("flat dense").tooltip(t('刷新市场目录'))
                with ui.row().classes("w-full gap-3 items-end no-wrap"):
                    self.ser_select = ui.select(dict(sorted(series_opts.items())),
                                                value=pre_series or None, label=t('选择市场'),
                                                with_input=True) \
                        .classes("flex-1").props("dense outlined")
                    self.tk_select = ui.select(dict(sorted(mk_options.items())),
                                               value=ticker or None, label=t('选择 ticker'),
                                               with_input=True) \
                        .classes("flex-1").props("dense outlined")
                self.q_info = ui.label(qerr or (quote or {}).get("title") or
                                       t('选择市场与 ticker 后自动加载行情')).classes("text-xs kd-mut")
                self.q_line = ui.label("").classes("text-sm font-mono")
                self.q_pos = ui.label("").classes("text-sm")
                with ui.card().classes("w-full gap-1 p-2 rounded-lg").props("flat dense"):
                    with ui.row().classes("w-full items-center gap-2"):
                        ui.label(t('实时成交 · DuckDB')).classes("kd-section")
                        ui.space()
                        self.trade_chart_info = ui.label(t('选择 ticker 后按所属市场自动订阅并绘图')) \
                            .classes("text-xs kd-mut")
                    self.trade_chart = ui.echart(self._trade_chart_options(
                        [], self._ts_epoch((quote or {}).get("open_time")),
                        self._ts_epoch((quote or {}).get("close_time")))) \
                        .classes("w-full h-52")
                # 均线独立图：放在实时成交图下方，避免与成交价重叠
                self.ma_card = ui.card().classes("w-full gap-1 p-2 rounded-lg") \
                    .props("flat dense")
                self.ma_card.visible = bool(self._ma_visible)
                with self.ma_card:
                    with ui.row().classes("w-full items-center gap-2"):
                        ui.label(t('均线（独立）')).classes("kd-section")
                        self.ma_checkboxes: dict = {}
                        for _key, _period, _color in TRADE_CHART_MAS:
                            _cb = ui.checkbox(
                                _key.upper(), value=(_key in self._ma_visible)) \
                                .props("dense").classes("text-[10px]")
                            _cb.on_value_change(
                                lambda e, k=_key: self._on_ma_checkbox(k, e.value))
                            self.ma_checkboxes[_key] = _cb
                        ui.space()
                        self.ma_chart_info = ui.label(t('基于实时成交价的滑动均线')) \
                            .classes("text-xs kd-mut")
                    self.ma_chart = ui.echart(self._ma_chart_options(
                        [], self._ts_epoch((quote or {}).get("open_time")),
                        self._ts_epoch((quote or {}).get("close_time")),
                        self._ma_visible)) \
                        .classes("w-full h-40")
                # 方向成交量图：放在均线图下方，0 轴上方=主动买 YES，下方=主动买 NO
                with ui.card().classes("w-full gap-1 p-2 rounded-lg").props("flat dense"):
                    with ui.row().classes("w-full items-center gap-2"):
                        ui.label(t('成交量（按秒）')).classes("kd-section")
                        ui.label(t('0 轴上方=主动买 YES，下方=主动买 NO')) \
                            .classes("text-[10px] kd-mut")
                        ui.space()
                        self.vol_chart_info = ui.label(t('按 taker_side 区分方向')) \
                            .classes("text-xs kd-mut")
                    self.vol_chart = ui.echart(self._volume_chart_options(
                        [], self._ts_epoch((quote or {}).get("open_time")),
                        self._ts_epoch((quote or {}).get("close_time")))) \
                        .classes("w-full h-32")
                # BRTI 15 分钟 K 线：只在 BTC 类市场显示，桶边界与 KXBTC15M 结算一致
                self.brti_card = ui.card().classes("w-full gap-1 p-2 rounded-lg") \
                    .props("flat dense")
                self.brti_card.visible = False
                with self.brti_card:
                    with ui.row().classes("w-full items-center gap-2"):
                        ui.label(t('BRTI 15 分钟 K 线')).classes("kd-section")
                        ui.label(t('桶边界 :00 / :15 / :30 / :45（与 BTC 15M 结算对齐）')) \
                            .classes("text-xs kd-mut")
                        ui.space()
                        self.brti_info = ui.label(t('等待数据…')) \
                            .classes("text-xs font-mono kd-mut")
                    self.brti_chart = ui.echart(self._brti_chart_options([])) \
                        .classes("w-full h-52")
                # CF Benchmarks 面板（选中 CF 类市场时动态渲染水位 + 曲线 + 差值）
                self.cfb_card = ui.card().classes("w-full gap-1 p-2 rounded-lg").props("flat dense")
                self.cfb_card.visible = False
                # CF vs Invest BTC 价差图：独立卡片，原地更新，避免被 CF 面板重绘清掉
                self.cf_spread_card = ui.card().classes("w-full gap-1 p-2 rounded-lg") \
                    .props("flat dense")
                self.cf_spread_card.visible = False
                with self.cf_spread_card:
                    with ui.row().classes("w-full items-center gap-2"):
                        self.cf_spread_title = ui.label(t('KXBTCPERP − CF 价差')) \
                            .classes("text-xs font-mono kd-mut")
                        self.cf_spread_range = ui.toggle(
                            {"30m": "30m", "1h": "1h", "2h": "2h"},
                            value="2h") \
                            .props("spread dense no-caps").classes("text-[10px]")
                        self.cf_spread_range.on_value_change(
                            lambda e: asyncio.ensure_future(self._render_cf_spread()))
                        ui.space()
                        self.cf_spread_value = ui.label("—").classes("text-xs font-mono")
                    self.cf_spread_hint = ui.label(t('等待数据…')) \
                        .classes("text-xs kd-mut italic")
                    self.cf_spread_chart = ui.echart({
                        "xAxis": {"type": "time"}, "yAxis": {"type": "value"},
                        "series": [],
                    }).classes("w-full h-36")
                    self.cf_spread_chart.visible = False

                if momentum:
                    # ===== 动量下单面板（方向手动选择，上涨腿信号仅作参考）=====
                    self.act_toggle = None
                    self.px_input = None
                    self.post_only = None
                    self.est_label = None
                    with ui.card().classes("w-full gap-2 p-3 rounded-lg") \
                            .props("flat").style("border:1px solid #1f2a24;"):
                        with ui.row().classes("w-full items-center gap-3"):
                            ui.label(t('买入方向（手动）')).classes("text-xs kd-mut")
                            self.mo_side_toggle = ui.toggle(
                                {"yes": t('买 YES'), "no": t('买 NO')}, value="yes") \
                                .props("dense no-caps").classes("text-xs")
                            ui.separator().props("vertical")
                            ui.label(t('上涨腿参考')).classes("text-xs kd-mut")
                            self.mo_dir_label = ui.label(t('—（仅参考，不参与下单）')) \
                                .classes("text-base font-semibold font-mono")
                            self.mo_trend_label = ui.label("") \
                                .classes("text-xs kd-mut font-mono")
                            ui.space()
                            self.mo_px_label = ui.label(t('买价 —')) \
                                .classes("text-sm font-mono")
                            self.mo_tp_label = ui.label(t('止盈 —')) \
                                .classes("text-sm font-mono")
                    with ui.row().classes("w-full gap-3 items-end"):
                        self.mo_mult_input = ui.number(t('止盈倍率'), value=1.10,
                                                       min=1.01, max=3.0, step=0.05,
                                                       precision=2).classes("w-36")
                        self.mo_sl_checkbox = ui.checkbox(t('止损（默认启用）'), value=True)
                        self.mo_sl_ratio = ui.number(t('止损比例'), value=0.90,
                                                     min=0.50, max=0.99, step=0.01,
                                                     precision=2).classes("w-28")
                        self.mo_sl_label = ui.label(t('止损 —')) \
                            .classes("text-sm font-mono")
                    with ui.row().classes("w-full gap-3 items-end"):
                        self.qty_input = ui.number(t('数量（张）'), value=qty or 1, min=1,
                                                   precision=0).classes("w-32")
                        self.sub_input = ui.number(t('子账户'), value=0, min=0,
                                                   precision=0).classes("w-28")
                        self.tif_toggle = ui.toggle(
                            {"immediate_or_cancel": t('IOC 立即成交'),
                             "good_till_canceled": t('GTC 挂单')},
                            value="immediate_or_cancel").props("dense")
                    self.mo_hint = ui.label(
                        t('下单瞬间拉最新盘口：买入价取该腿卖一价，止盈价 = 买价 × 倍率（向上取整到 0.01）。买单成交后立即挂 GTC 止盈卖单；若启用止损，则每秒监控该腿 bid，跌破止损线自动撤止盈并挂 GTC 止损卖单（限价 = 市价 - 0.01）')) \
                        .classes("text-xs kd-mut italic")
                    with ui.row().classes("w-full justify-end gap-2"):
                        self._api_btn(t('刷新行情'), icon="refresh",
                                      coro=self.reload_quote).props("flat")
                        self._api_btn(t('动量买入'), icon="trending_up",
                                      coro=self._submit_momentum_trade) \
                            .props("unelevated color=positive")
                else:
                    self.mo_side_toggle = None
                    default_action = "sell_yes" if leg == "yes" else ("sell_no" if leg == "no" else "buy_yes")
                    self.act_toggle = ui.toggle(
                        {key: t(label) for key, label in ACTION_LABEL.items()}, value=default_action) \
                        .props("spread dense no-caps").classes("kd-actions")
                    with ui.row().classes("w-full gap-3 items-end"):
                        self.px_input = ui.number(t('价格（所选合约，美元）'), value=0.5,
                                                  min=0.01, max=0.99, step=0.01,
                                                  precision=2).classes("w-52")
                        self.qty_input = ui.number(t('数量（张）'), value=qty or 1, min=1,
                                                   precision=0).classes("w-36")
                        self.sub_input = ui.number(t('子账户'), value=0, min=0,
                                                   precision=0).classes("w-32")
                        self.tif_toggle = ui.toggle(
                            {"immediate_or_cancel": t('IOC 立即成交'), "good_till_canceled": t('GTC 挂单')},
                            value=prefer_tif).props("dense")
                    with ui.row().classes("w-full gap-3 items-center"):
                        self.post_only = ui.checkbox(t('只做 maker（post-only）'))
                        self.est_label = ui.label("").classes("text-sm kd-mut")
                    with ui.row().classes("w-full justify-end gap-2"):
                        self._api_btn(t('刷新行情'), icon="refresh", coro=self.reload_quote).props("flat")
                        self._api_btn(t('提交订单'), icon="send", coro=self.submit_trade).props("unelevated")

                self._set_quote(quote)
                if not momentum:
                    self.act_toggle.on_value_change(lambda e: self._on_action_change(e.value))
                self.cat_select.on_value_change(lambda e: self._on_category_pick(e.value))
                self.freq_select.on_value_change(lambda e: self._on_freq_pick())
                self.ser_select.on_value_change(
                    lambda e: asyncio.create_task(self._on_series_pick(e.value)))
                self.tk_select.on_value_change(
                    lambda e: asyncio.create_task(self._on_market_pick(e.value)))
                if momentum:
                    self.mo_side_toggle.on_value_change(
                        lambda _: self._render_momentum_panel())
                    self.mo_mult_input.on_value_change(lambda _: self._render_momentum_panel())
                    self.mo_sl_checkbox.on_value_change(lambda _: self._render_momentum_panel())
                    self.mo_sl_ratio.on_value_change(lambda _: self._render_momentum_panel())
                    self.qty_input.on_value_change(lambda _: self._render_momentum_panel())
                else:
                    for el in (self.px_input, self.qty_input):
                        el.on_value_change(lambda _: self._update_est())

            self._trade_momentum = momentum
            if not momentum:
                self._on_action_change(default_action)
                self._update_est()
            self._update_est()
            self._trade_chart_ticker = ticker or ""
            self._bind_trade_ticks(ticker or "")
            # BRTI K 线缓存只对本次对话框有效，重新打开时重新聚合
            self._brti_candles = []
            self._brti_last_fetch = 0.0
            self._brti_bucket = None
            # open_trade 由后台任务执行，await 后没有默认 slot；计时器必须显式挂到对话框。
            with self.trade_dlg:
                self._trade_chart_timer = ui.timer(2.0, self.refresh_trade_chart)
                self._cf_quote_timer = ui.timer(2.0, self.refresh_cf_quote_panel)
                self._brti_timer = ui.timer(2.0, self._refresh_brti_kline)
                if momentum:
                    self._mo_timer = ui.timer(2.0, self._refresh_momentum_panel)
            self.trade_dlg.open()
            if ticker:
                asyncio.create_task(self._activate_trade_chart(ticker))
                asyncio.create_task(self._refresh_brti_kline())
            print(f"[open_trade] total={time.perf_counter()-_t0:.2f}s")
        finally:
            self._trade_opening = False

    def _freqs_for(self, category: Optional[str]) -> list:
        found = {s["frequency"] for s in self._catalog
                 if s["category"] == category and s["frequency"]}
        ordered = [f for f in FREQ_ORDER if f in found]
        return ordered + sorted(found - set(ordered))

    def _series_options(self, category: Optional[str],
                        freq: Optional[str]) -> dict:
        return {s["ticker"]: s["title"] for s in self._catalog
                if s["category"] == category and s["frequency"] == freq}

    def _apply_series_filter(self) -> None:
        self.ser_select.options = self._series_options(
            self.cat_select.value, self.freq_select.value)
        self.ser_select.value = None
        self.ser_select.update()
        self.tk_select.options = {}
        self.tk_select.value = None
        self.tk_select.update()

    def _on_category_pick(self, category: Optional[str]) -> None:
        freqs = self._freqs_for(category)
        self.freq_select.options = {f: t(FREQ_CN.get(f, f)) for f in freqs}
        self.freq_select.value = freqs[0] if freqs else None
        self.freq_select.update()
        self._apply_series_filter()

    def _on_freq_pick(self) -> None:
        self._apply_series_filter()

    async def reload_catalog(self) -> None:
        try:
            catalog = await run.io_bound(self.api.series_catalog, True)
        except Exception as ex:
            self.notify(t('市场目录刷新失败：{v0}', v0=ex), type="negative")
            return
        # 强制刷新后写回本地缓存，下次打开下单框直接读库
        try:
            await run.io_bound(db.save_series_catalog, self.api.env, catalog)
        except Exception as ex:
            self.notify(t('市场目录写入本地库失败：{v0}', v0=ex), type="negative")
        self._catalog = [s for s in catalog if _allowed_series(s)]
        self._catalog_env = self.api.env
        cats = sorted({s["category"] for s in self._catalog})
        self.cat_select.options = {c: t(CATEGORY_CN.get(c, c)) for c in cats}
        if self.cat_select.value not in cats:
            self.cat_select.value = "Crypto" if "Crypto" in cats else (cats[0] if cats else None)
        self.cat_select.update()
        freqs = self._freqs_for(self.cat_select.value)
        self.freq_select.options = {f: t(FREQ_CN.get(f, f)) for f in freqs}
        if self.freq_select.value not in freqs:
            self.freq_select.value = freqs[0] if freqs else None
        self.freq_select.update()
        self._apply_series_filter()
        self.notify(t('市场目录已刷新（{v0} 个分类）', v0=len(cats)), type="positive")

    async def _on_series_pick(self, series_ticker: Optional[str]) -> None:
        if not series_ticker:
            return
        try:
            rows = await run.io_bound(self.api.markets_by_series, series_ticker)
        except Exception as ex:
            self.notify(t('ticker 列表获取失败：{v0}', v0=ex), type="negative")
            return
        self.tk_select.options = {m["ticker"]: m["label"] for m in rows}
        self.tk_select.value = None
        self.tk_select.update()
        if not rows:
            self.notify(t('该市场当前没有在交易的 ticker'), type="warning")
        elif len(rows) == 1:
            self.tk_select.value = rows[0]["ticker"]
            self._trade_chart_ticker = rows[0]["ticker"]
            self._bind_trade_ticks(rows[0]["ticker"])
            await asyncio.gather(
                self.reload_quote(), self._activate_trade_chart(rows[0]["ticker"]))

    async def _on_market_pick(self, ticker: Optional[str]) -> None:
        self._trade_chart_ticker = ticker or ""
        self._bind_trade_ticks(ticker or "")
        if ticker:
            await asyncio.gather(self.reload_quote(), self._activate_trade_chart(ticker))
        else:
            self._trade_chart_last_rows = []
            self._trade_chart_last_open = None
            self._trade_chart_last_close = None
            if chart := self._el("trade_chart"):
                chart.options.clear()
                chart.options.update(self._trade_chart_options([]))
                chart.update()
            if ma_chart := self._el("ma_chart"):
                ma_chart.options.clear()
                ma_chart.options.update(self._ma_chart_options(
                    [], None, None, self._ma_visible))
                ma_chart.update()
            if ma_card := self._el("ma_card"):
                ma_card.visible = bool(self._ma_visible)
            if vol_chart := self._el("vol_chart"):
                vol_chart.options.clear()
                vol_chart.options.update(self._volume_chart_options([], None, None))
                vol_chart.update()
            self._brti_hide()
            if info := self._el("trade_chart_info"):
                info.set_text(t('选择 ticker 后按所属市场自动订阅并绘图'))

    def _on_trade_dialog_change(self, e) -> None:
        if not e.value:
            self._stop_trade_chart()
            if self._cf_quote_timer is not None:
                self._cf_quote_timer.active = False
                self._cf_quote_timer = None
            if self._brti_timer is not None:
                self._brti_timer.active = False
                self._brti_timer = None
            if getattr(self, "_mo_timer", None) is not None:
                self._mo_timer.active = False
                self._mo_timer = None

    def _stop_trade_chart(self) -> None:
        self._unbind_trade_ticks()
        if self._trade_chart_timer is not None:
            self._trade_chart_timer.active = False
            self._trade_chart_timer = None
        if self._brti_timer is not None:
            self._brti_timer.active = False
            self._brti_timer = None
        self._trade_chart_ticker = ""
        self._trade_chart_last_rows = []
        self._trade_chart_last_open = None
        self._trade_chart_last_close = None

    async def _activate_trade_chart(self, ticker: str) -> None:
        """选中 ticker 时订阅其所属市场，由后台自动轮换该市场的 ticker。"""
        if not (self.api and self.sess):
            return
        try:
            sub = self._ws_subscriber()
            series_ticker = self.ser_select.value or ticker.split("-", 1)[0]
            await sub.add_series(series_ticker)
            if ticker not in sub.tickers:
                await sub.refresh_markets()
            await sub.start()
        except Exception as ex:
            if ticker == self._trade_chart_ticker:
                self.notify(t('实时成交订阅失败：{v0}', v0=ex), type="negative")
            return
        await self.refresh_trade_chart()

    @staticmethod
    def _ts_epoch(value) -> Optional[float]:
        """把 Kalshi 的 ISO/秒/毫秒时间转成 epoch 秒，失败返回 None。"""
        if value is None or value == "":
            return None
        if isinstance(value, (int, float)):
            v = float(value)
            return v / 1000.0 if v > 1e11 else v
        try:
            text = str(value).replace("Z", "+00:00")
            return datetime.fromisoformat(text).timestamp()
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _aggregate_trades_per_second(rows: list) -> list:
        """把逐笔成交按秒聚合：VWAP 作为该秒价格，count 求和。

        同时按 taker_side 拆分主动买量：side=yes 计入 vol_yes（主动买 YES），
        side=no 计入 vol_no（主动买 NO）；side 缺失的成交不计入方向量。
        """
        buckets: dict[int, list] = {}
        for r in rows:
            if r.get("price") is None or r.get("ts") is None:
                continue
            sec = int(r["ts"])
            price = float(r["price"])
            qty = float(r.get("count") or 0.0)
            side = str(r.get("side") or "").strip().lower()
            b = buckets.setdefault(sec, [0.0, 0.0, 0, 0.0, 0.0])
            b[0] += price * qty
            b[1] += qty
            b[2] += 1
            if side == "yes":
                b[3] += qty
            elif side == "no":
                b[4] += qty
        return [{
            "ts": sec,
            "price": (b[0] / b[1]) if b[1] else None,
            "count": b[1],
            "trades": b[2],
            "vol_yes": b[3],
            "vol_no": b[4],
        } for sec, b in sorted(buckets.items()) if b[1]]

    @staticmethod
    def _trade_chart_options(rows: list,
                             open_ts: Optional[float] = None,
                             close_ts: Optional[float] = None) -> dict:
        data = [[int(r["ts"]) * 1000, r.get("price"), r.get("count") or 0.0]
                for r in rows if r.get("price") is not None]
        xaxis = {"type": "time", "axisLabel": {"fontSize": 9, "color": "#888"},
                 "axisLine": {"lineStyle": {"color": "#333"}}}
        # X 轴固定在该 ticker 的市场时间范围内
        if open_ts is not None:
            xaxis["min"] = int(open_ts * 1000)
        if close_ts is not None:
            xaxis["max"] = int(close_ts * 1000)
        show_symbol = len(data) <= 120
        return {
            "animationDurationUpdate": 250,
            "grid": {"left": 52, "right": 48, "top": 16, "bottom": 34},
            "tooltip": {"trigger": "axis"},
            "xAxis": xaxis,
            "yAxis": {"type": "value", "name": "YES $", "scale": True, "min": 0, "max": 1,
                      "axisLabel": {"fontSize": 9, "color": "#888"},
                      "splitLine": {"lineStyle": {"color": "#222"}}},
            "dataZoom": [{"type": "inside", "start": 0, "end": 100}],
            "series": [
                {"name": t('成交价'), "type": "line", "data": data,
                 "encode": {"x": 0, "y": 1}, "showSymbol": show_symbol,
                 "symbolSize": 4,
                 "lineStyle": {"color": "#35e0a1", "width": 1.6},
                 "itemStyle": {"color": "#35e0a1"}},
            ],
        }

    @staticmethod
    def _volume_chart_options(rows: list,
                              open_ts: Optional[float] = None,
                              close_ts: Optional[float] = None) -> dict:
        """按秒聚合的方向成交量：0 轴上方为主动买 YES，下方为主动买 NO。"""
        yes_data = [[int(r["ts"]) * 1000, r.get("vol_yes") or 0.0]
                    for r in rows if (r.get("vol_yes") or 0.0) > 0]
        no_data = [[int(r["ts"]) * 1000, -(r.get("vol_no") or 0.0)]
                   for r in rows if (r.get("vol_no") or 0.0) > 0]
        xaxis = {"type": "time", "axisLabel": {"fontSize": 9, "color": "#888"},
                 "axisLine": {"lineStyle": {"color": "#333"}}}
        if open_ts is not None:
            xaxis["min"] = int(open_ts * 1000)
        if close_ts is not None:
            xaxis["max"] = int(close_ts * 1000)
        return {
            "animationDurationUpdate": 250,
            "grid": {"left": 52, "right": 48, "top": 16, "bottom": 34},
            "tooltip": {"trigger": "axis"},
            "legend": {"top": 0, "right": 48, "itemWidth": 8, "itemHeight": 8,
                       "textStyle": {"fontSize": 9, "color": "#888"}},
            "xAxis": xaxis,
            "yAxis": {"type": "value", "name": t('张数'), "scale": True,
                      "axisLabel": {"fontSize": 9, "color": "#888"},
                      "splitLine": {"lineStyle": {"color": "#222"}}},
            "dataZoom": [{"type": "inside", "start": 0, "end": 100}],
            "series": [
                {"name": t('主动买 YES'), "type": "bar", "data": yes_data,
                 "encode": {"x": 0, "y": 1},
                 "itemStyle": {"color": "rgba(53,224,161,.55)"}},
                {"name": t('主动买 NO'), "type": "bar", "data": no_data,
                 "encode": {"x": 0, "y": 1},
                 "itemStyle": {"color": "rgba(255,107,122,.55)"}},
            ],
        }


    @staticmethod
    def _compute_ma_series(data: list, ma_visible: Optional[set] = None) -> list:
        """按秒聚合点的价格序列计算 SMA，返回 ECharts series 列表（供独立均线图使用）。"""
        visible = ma_visible if ma_visible is not None else set(TRADE_CHART_MA_DEFAULT)
        prices = [d[1] for d in data]
        out = []
        for key, period, color in TRADE_CHART_MAS:
            if key not in visible or len(prices) < period:
                continue
            window: list = []
            ma_data = []
            for i, p in enumerate(prices):
                window.append(p)
                if len(window) > period:
                    window.pop(0)
                if len(window) == period:
                    ma_data.append([data[i][0], sum(window) / period])
            out.append({
                "name": key.upper(), "type": "line", "data": ma_data,
                "encode": {"x": 0, "y": 1}, "showSymbol": False,
                "lineStyle": {"color": color, "width": 1.4},
                "itemStyle": {"color": color},
            })
        return out

    @staticmethod
    def _ma_chart_options(rows: list,
                          open_ts: Optional[float] = None,
                          close_ts: Optional[float] = None,
                          ma_visible: Optional[set] = None) -> dict:
        """独立均线图：仅画选中的均线，纵轴与成交价同为 0~1，时间窗与上图一致。"""
        data = [[int(r["ts"]) * 1000, r.get("price"), r.get("count") or 0.0]
                for r in rows if r.get("price") is not None]
        xaxis = {"type": "time", "axisLabel": {"fontSize": 9, "color": "#888"},
                 "axisLine": {"lineStyle": {"color": "#333"}}}
        if open_ts is not None:
            xaxis["min"] = int(open_ts * 1000)
        if close_ts is not None:
            xaxis["max"] = int(close_ts * 1000)
        return {
            "animationDurationUpdate": 250,
            "grid": {"left": 52, "right": 48, "top": 16, "bottom": 34},
            "tooltip": {"trigger": "axis"},
            "xAxis": xaxis,
            "yAxis": {"type": "value", "name": "MA $", "scale": True, "min": 0, "max": 1,
                      "axisLabel": {"fontSize": 9, "color": "#888"},
                      "splitLine": {"lineStyle": {"color": "#222"}}},
            "dataZoom": [{"type": "inside", "start": 0, "end": 100}],
            "series": DeskUI._compute_ma_series(data, ma_visible),
        }

    def _bind_trade_ticks(self, ticker: str) -> None:
        """把逐笔成交接到当前下单框：每个 trade 到达即刷新价格。"""
        self._unbind_trade_ticks()
        if not ticker or not (self.api and self.sess):
            return
        try:
            sub = self._ws_subscriber()
        except Exception:
            return

        def _on_tick(row: dict) -> None:
            try:
                if row.get("ticker") != self._trade_chart_ticker:
                    return
                if not self.trade_dlg.value:
                    return
                q = self._quote or {}
                if q.get("ticker") != row.get("ticker"):
                    return
                # 成交价先即时上屏，盘口（买一/卖一）随后由后台线程补齐
                q["last"] = row.get("price", q.get("last"))
                self._apply_live_quote(dict(q))
                self._trade_tick_pending = True
                if self._trade_book_task is None or self._trade_book_task.done():
                    self._trade_book_task = asyncio.create_task(
                        self._drain_trade_book())
            except Exception:
                pass

        self._trade_tick_cb = _on_tick
        sub.add_listener(_on_tick)

    def _unbind_trade_ticks(self) -> None:
        self._trade_tick_pending = False
        cb = self._trade_tick_cb
        self._trade_tick_cb = None
        if not cb:
            return
        try:
            self._ws_subscriber().remove_listener(cb)
        except Exception:
            pass

    async def _drain_trade_book(self) -> None:
        """逐笔成交触发的盘口刷新：合并连续成交、走线程池，避免卡界面。"""
        while self._trade_tick_pending and self.trade_dlg.value:
            self._trade_tick_pending = False
            await asyncio.sleep(0.3)   # 合并短时间内的多笔成交
            ticker = self._trade_chart_ticker
            if not ticker or not self.trade_dlg.value:
                return
            # 逐笔成交可能每秒来好几笔，盘口不能跟着每笔都回源（会很快触发 429）
            quote = await self._quote_throttled(ticker, 5.0)
            if not quote or ticker != self._trade_chart_ticker:
                return
            self._apply_live_quote(quote)

    async def refresh_trade_chart(self) -> None:
        ticker = self._trade_chart_ticker
        if (self._trade_chart_busy or not ticker or not self.api
                or not self._el("trade_chart") or not self.trade_dlg.value):
            return
        self._trade_chart_busy = True
        try:
            q = self._quote or {}
            open_ts = self._ts_epoch(q.get("open_time"))
            close_ts = self._ts_epoch(q.get("close_time"))
            raw, live = await asyncio.gather(
                run.io_bound(
                    db.market_trades_range, self.api.env, ticker,
                    int(open_ts) if open_ts else None,
                    int(close_ts) if close_ts else None),
                self._quote_throttled(ticker),
            )
            if ticker != self._trade_chart_ticker or not self.trade_dlg.value:
                return
            # 行情条同图一起刷新，取最新买一/卖一/最新价
            if live:
                self._apply_live_quote(live)
            rows = self._aggregate_trades_per_second(raw)
            self._trade_chart_last_rows = rows
            self._trade_chart_last_open = open_ts
            self._trade_chart_last_close = close_ts
            chart = self._el("trade_chart")
            if not chart:
                return
            chart.options.clear()
            chart.options.update(self._trade_chart_options(rows, open_ts, close_ts))
            chart.update()
            if ma_chart := self._el("ma_chart"):
                ma_chart.options.clear()
                ma_chart.options.update(self._ma_chart_options(
                    rows, open_ts, close_ts, self._ma_visible))
                ma_chart.update()
            if ma_card := self._el("ma_card"):
                ma_card.visible = bool(self._ma_visible)
            if vol_chart := self._el("vol_chart"):
                vol_chart.options.clear()
                vol_chart.options.update(
                    self._volume_chart_options(rows, open_ts, close_ts))
                vol_chart.update()
            snap = self._ws_subscriber().snapshot()
            if info := self._el("trade_chart_info"):
                if rows:
                    last = rows[-1]
                    info.set_text(
                        t('{v0} · {v1} 笔 → 秒聚合 {v2} 点 · 最新 {v3} · {v4} · {v5}', v0=ticker, v1=len(raw), v2=len(rows), v3=usd(last.get('price')), v4=fmt_ts(last.get('ts')), v5=snap['status']))
                else:
                    info.set_text(t('{v0} 已加入订阅，等待首笔成交 · {v1}', v0=ticker, v1=snap['status']))
        except Exception as ex:
            if info := self._el("trade_chart_info"):
                info.set_text(t('成交图加载失败：{v0}', v0=str(ex)[:120]))
        finally:
            self._trade_chart_busy = False

    def _on_ma_checkbox(self, key: str, value: bool) -> None:
        """均线图例开关变化：更新可见集合，用缓存数据就地重绘独立均线图（不重查库）。"""
        if value:
            self._ma_visible.add(key)
        else:
            self._ma_visible.discard(key)
        self._repaint_ma_chart()

    def _repaint_ma_chart(self) -> None:
        """用最近一次缓存的秒聚合数据重绘独立均线图，并按可见集合显隐卡片。"""
        if ma_card := self._el("ma_card"):
            ma_card.visible = bool(self._ma_visible)
        chart = self._el("ma_chart")
        if not chart:
            return
        chart.options.clear()
        chart.options.update(self._ma_chart_options(
            self._trade_chart_last_rows,
            self._trade_chart_last_open,
            self._trade_chart_last_close,
            self._ma_visible))
        chart.update()

    async def _safe_quote(self, ticker: str) -> Optional[dict]:
        """拉取最新行情，失败静默返回 None（不打断图的刷新）。"""
        try:
            return await run.io_bound(self.api.quote, ticker)
        except Exception:
            return None

    async def _quote_throttled(self, ticker: str, min_interval: float = 10.0) -> Optional[dict]:
        """行情节流：同一 ticker 至少间隔 min_interval 秒才回源一次。

        成交图每 2 秒重绘一次，若每次都 GET /markets/{ticker} 就是 30 次/分钟，
        很容易把 API Key 打到 429；WS 已经在推逐笔成交，盘口没必要刷这么快。
        """
        now = time.time()
        if ticker == self._quote_cache_ticker and (now - self._quote_cache_ts) < min_interval:
            return None
        quote = await self._safe_quote(ticker)
        if quote:
            self._quote_cache_ticker, self._quote_cache_ts = ticker, now
        return quote

    # ---------- BRTI 15 分钟 K 线（与 KXBTC15M 结算窗口对齐） ----------
    _BRTI_KL_HOURS = 8.0     # 回看窗口（小时）
    _BRTI_KL_MS = 900000     # 15 分钟桶宽（毫秒）

    @classmethod
    def _brti_bucket_start(cls, ts_ms: int) -> int:
        """把毫秒时间戳对齐到所属 15 分钟桶的起点（:00 / :15 / :30 / :45）。

        本机时区为 UTC+8 整小时偏移，本地 :00/:15/:30/:45 与 epoch 季度边界重合，
        因此直接按 900000ms 取整即可与 KXBTC15M 的结算窗口一一对应。
        """
        return (int(ts_ms) // cls._BRTI_KL_MS) * cls._BRTI_KL_MS

    def _load_brti_candles(self) -> list:
        """从 DuckDB 取近 N 小时 BRTI tick，聚合成 15 分钟 OHLC（在 io 线程执行）。"""
        now_ms = int(time.time() * 1000)
        since_ms = self._brti_bucket_start(
            now_ms - int(self._BRTI_KL_HOURS * 3600 * 1000))
        try:
            rows = db.cfb_ticks_range(self.api.env, "BRTI", since_ms)
        except Exception:
            return []
        buckets: dict[int, dict] = {}
        for r in rows:
            ts, val = r.get("time_ms"), r.get("value")
            if ts is None or val is None:
                continue
            start = self._brti_bucket_start(ts)
            b = buckets.get(start)
            if b is None:
                buckets[start] = {"t": start, "open": val, "high": val,
                                  "low": val, "close": val}
            else:
                b["high"] = max(b["high"], val)
                b["low"] = min(b["low"], val)
                b["close"] = val
        return [buckets[k] for k in sorted(buckets)]

    @staticmethod
    def _brti_chart_options(candles: list) -> dict:
        """BRTI 15 分钟蜡烛图：绿涨红跌，X 轴按桶起点显示 HH:MM。"""
        up, down = "#35e0a1", "#ef4444"
        cats, prev_day = [], None
        for c in candles:
            t = datetime.fromtimestamp(c["t"] / 1000.0)
            # 跨天只在当天第一根前加日期，避免长时间缺口后 HH:MM 重复看不出来
            cats.append(f"{t:%m-%d %H:%M}" if t.date() != prev_day else f"{t:%H:%M}")
            prev_day = t.date()
        data = [[round(c["open"], 2), round(c["close"], 2),
                 round(c["low"], 2), round(c["high"], 2)] for c in candles]
        return {
            "animation": False,
            "grid": {"left": 64, "right": 16, "top": 12, "bottom": 26},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "cross"}},
            "xAxis": {"type": "category", "data": cats,
                      "axisLabel": {"fontSize": 9, "color": "#888"},
                      "axisLine": {"lineStyle": {"color": "#333"}}},
            "yAxis": {"type": "value", "scale": True, "name": "BRTI $",
                      "nameTextStyle": {"fontSize": 9, "color": "#888"},
                      "axisLabel": {"fontSize": 9, "color": "#888"},
                      "splitLine": {"lineStyle": {"color": "#222"}}},
            "series": [{
                "name": "BRTI 15m",
                "type": "candlestick",
                "data": data,
                "barMaxWidth": 14,
                "itemStyle": {"color": up, "color0": down,
                              "borderColor": up, "borderColor0": down},
            }],
        }

    def _brti_hide(self) -> None:
        if card := self._el("brti_card"):
            card.visible = False

    async def _refresh_brti_kline(self) -> None:
        """BRTI 15 分钟 K 线：仅 BTC 类市场显示；20 秒回库聚合，2 秒贴 WS 最新价。"""
        if not (self.api and self._quote and self.trade_dlg.value):
            return
        if not self._el("brti_card") or not self._el("brti_chart"):
            return
        if self.cf_index_id_for_ticker(self._quote.get("ticker", "")) != "BRTI":
            self._brti_hide()
            return
        if self._brti_busy:
            return
        self._brti_busy = True
        try:
            now = time.time()
            start = self._brti_bucket_start(int(now * 1000))
            # 进入新桶 / 缓存过期时才回库重算，其余周期只更新当前这根蜡烛
            if (not self._brti_candles or start != self._brti_bucket
                    or now - self._brti_last_fetch >= 20):
                candles = await run.io_bound(self._load_brti_candles)
                if not self.trade_dlg.value:
                    return
                self._brti_candles = candles
                self._brti_last_fetch = now
                self._brti_bucket = start
            candles = [dict(c) for c in self._brti_candles]
            live = ((self.cfb_latest or {}).get("BRTI") or {}).get("value")
            if candles and live is not None and candles[-1]["t"] == start:
                last = candles[-1]
                last["close"] = live
                last["high"] = max(last["high"], live)
                last["low"] = min(last["low"], live)
            if card := self._el("brti_card"):
                card.visible = True
            if chart := self._el("brti_chart"):
                chart.options.clear()
                chart.options.update(self._brti_chart_options(candles))
                chart.update()
            if info := self._el("brti_info"):
                if candles:
                    last = candles[-1]
                    t0 = datetime.fromtimestamp(last["t"] / 1000.0)
                    t1 = datetime.fromtimestamp(last["t"] / 1000.0 + 900)
                    info.set_text(
                        t('近 {v0} 根 · {v1:%m-%d %H:%M}–{v2:%H:%M}  开 {v3} 高 {v4} 低 {v5} 现 {v6}', v0=len(candles), v1=t0, v2=t1, v3=usd(last['open']), v4=usd(last['high']), v5=usd(last['low']), v6=usd(last['close'])))
                else:
                    info.set_text(t('暂无 BRTI tick，等待 CFB 采集'))
        except Exception as ex:
            if info := self._el("brti_info"):
                info.set_text(t('K 线加载失败：{v0}', v0=str(ex)[:100]))
        finally:
            self._brti_busy = False

    @staticmethod
    def _price_line_text(quote: dict) -> str:
        return (
            t('YES 买一 {v0} / 卖一 {v1}    NO 买一 {v2} / 卖一 {v3}    最新 {v4}', v0=usd(quote.get('yes_bid')), v1=usd(quote.get('yes_ask')), v2=usd(quote.get('no_bid')), v3=usd(quote.get('no_ask')), v4=usd(quote.get('last')))
        )

    def _apply_live_quote(self, quote: dict) -> None:
        """只把最新买卖价并入当前行情条，不重绘 CF 面板、不动用户输入的价格。"""
        cur = self._quote
        if not cur or quote.get("ticker") != cur.get("ticker"):
            return
        for k in ("yes_bid", "yes_ask", "no_bid", "no_ask", "last", "status"):
            cur[k] = quote.get(k)
        if line := self._el("q_line"):
            line.set_text(self._price_line_text(cur))

    def _set_quote(self, quote: Optional[dict]) -> None:
        self._quote = quote
        if not quote:
            self.q_line.set_text("")
            self._cfb_hide()
            self._brti_hide()
            return
        p = self.pos_by_ticker.get(quote.get("ticker") or "")
        self.q_line.set_text(self._price_line_text(quote))
        self.q_info.set_text(
            t('{v0}\u3000状态：{v1}\u3000收盘：{v2}', v0=quote.get('title') or '', v1=quote.get('status') or '—', v2=fmt_ts(quote.get('close_time'))))
        if p:
            self.q_pos.set_text(
                t('当前持仓：YES {v0} 张 / NO {v1} 张\u3000敞口 {v2}', v0=int(p['yes_qty']), v1=int(p['no_qty']), v2=usd(p.get('exposure'))))
        else:
            self.q_pos.set_text(t('当前持仓：无'))
        # 触发 CF Benchmarks 面板异步渲染
        asyncio.create_task(self._render_cfb_panel(quote))

    def _cfb_hide(self) -> None:
        """隐藏 CF 面板并清空内容。"""
        if card := self._el("cfb_card"):
            card.clear()
            card.visible = False
        if card := self._el("cf_spread_card"):
            card.visible = False

    @staticmethod
    def _fmt_duration(sec: Optional[float]) -> str:
        if sec is None or sec < 0 or sec != sec:
            return "—"
        sec = int(round(sec))
        if sec >= 3600:
            return t('{v0}小时{v1}分', v0=sec // 3600, v1=(sec % 3600) // 60)
        if sec >= 60:
            return t('{v0}分{v1:02d}秒', v0=sec // 60, v1=sec % 60)
        return t('{v0}秒', v0=sec)

    @staticmethod
    def _cf_rate_per_sec(recent: list) -> Optional[float]:
        """用最近一段 CF tick 做线性回归，返回 USD/秒 的变化速率。"""
        pts = [(int(r["time_ms"]) / 1000.0, float(r["value"])) for r in recent
               if r.get("time_ms") and r.get("value") is not None]
        if len(pts) < 3:
            return None
        pts.sort(key=lambda x: x[0])
        span = pts[-1][0] - pts[0][0]
        if span < 20:
            return None
        mx = sum(p[0] for p in pts) / len(pts)
        my = sum(p[1] for p in pts) / len(pts)
        var = sum((p[0] - mx) ** 2 for p in pts)
        if var <= 0:
            return None
        cov = sum((p[0] - mx) * (p[1] - my) for p in pts)
        return cov / var

    @classmethod
    def _cf_reach_metric(cls, recent: list, cur: Optional[float],
                         strike: Optional[float], close_ts: Optional[float],
                         now_ts: float, is_below: bool = False) -> Optional[dict]:
        """达成时间指标：以当前速率到目标的耗时 vs 距收盘剩余时间。"""
        if cur is None or strike is None:
            return None
        rate = cls._cf_rate_per_sec(recent)
        rate_min = (rate * 60.0) if rate is not None else None
        remaining = (close_ts - now_ts) if close_ts else None
        if remaining is not None and remaining < 0:
            remaining = 0.0
        if rate is None:
            return {"ok": None, "text": t('速率样本不足，暂无法估算'),
                    "rate_min": None, "eta": None, "remaining": remaining}
        # 已处于 YES 区间：判断按当前速率能否保持到收盘
        already = (cur <= strike) if is_below else (cur >= strike)
        if already:
            holding = (rate > 0) if is_below else (rate < 0)   # 朝不利方向
            if not holding:
                text = t('已 YES，当前速率向上/持平，可保持至收盘')
                ok = True
                eta = None
            else:
                eta = abs(cur - strike) / abs(rate)
                if remaining is None:
                    text = t('已 YES，按当前速率约 {v0} 后跌破', v0=cls._fmt_duration(eta))
                    ok = None
                else:
                    ok = eta >= remaining
                    text = (t('已 YES，按当前速率约 {v0} 后跌破，{v1}', v0=cls._fmt_duration(eta), v1=t('可保持到收盘') if ok else t('早于收盘')))
            return {"ok": ok, "text": text, "rate_min": rate_min,
                    "eta": eta, "remaining": remaining}
        # 尚未达成：需要朝目标方向移动
        need_up = not is_below
        approaching = (rate > 0) if need_up else (rate < 0)
        if not approaching:
            text = (t('按当前速率无法达成（方向相反）') if remaining is None
                    else t('按当前速率无法达成，剩余 {v0}', v0=cls._fmt_duration(remaining)))
            return {"ok": False, "text": text, "rate_min": rate_min,
                    "eta": None, "remaining": remaining}
        eta = abs(strike - cur) / abs(rate)
        if remaining is None:
            text = t('预计 {v0} 后达成（缺少收盘时间）', v0=cls._fmt_duration(eta))
            ok = None
        else:
            ok = eta <= remaining
            if ok:
                text = (t('预计 {v0} 后达成，距收盘还有 {v1}', v0=cls._fmt_duration(eta), v1=cls._fmt_duration(remaining)))
            else:
                text = (t('预计 {v0} 后达成，晚于收盘 {v1}', v0=cls._fmt_duration(eta), v1=cls._fmt_duration(eta - remaining)))
        return {"ok": ok, "text": text, "rate_min": rate_min,
                "eta": eta, "remaining": remaining}

    @staticmethod
    def _cf_strike_from_ticker(ticker: str) -> Optional[float]:
        """从 ticker 末段兜底解析目标价。

        支持两种真实格式：
        - KXBTCD-26NOV1717-T73749.99 / -B73625 → 去前缀 T/B
        - KXBTCMAXY-26DEC31-67000 → 纯数字
        注意 KXBTC15M-26NOV162215-15 的末段 15 是市场序号，不是目标价，
        这类 15 分钟系列必须走 market.floor_strike。
        """
        if not ticker:
            return None
        series = ticker.split("-", 1)[0].upper()
        tail = ticker.rsplit("-", 1)[-1].strip()
        if tail[:1] in ("T", "B") and tail[1:].replace(".", "", 1).isdigit():
            return float(tail[1:])
        if tail.replace(".", "", 1).isdigit():
            val = float(tail)
            if "15M" in series or val < 100:
                return None
            return val
        return None

    async def _render_cfb_panel(self, quote: dict) -> None:
        """异步渲染 CF Benchmarks 面板：水位 + 曲线 + 差值。

        - ticker 不是 CF 标的 → 隐藏面板
        - 是 CF 标的但 DuckDB 里还没数据 → 显示占位文字
        - 有数据 → 画 ECharts 折线 + 显示实时价/目标价/差值
        """
        ticker = quote.get("ticker", "")
        idx_id = self.cf_index_id_for_ticker(ticker)
        if not idx_id:
            self._cfb_hide()
            return
        if not self.api:
            self._cfb_hide()
            return
        card = self._el("cfb_card")
        if not card:
            return
        # 查 DuckDB 历史（24h 画图 + 5min 算速率）
        try:
            history, recent, latest = await asyncio.gather(
                run.io_bound(db.cfb_history, self.api.env, idx_id,
                             hours=24.0, limit=300),
                run.io_bound(db.cfb_history, self.api.env, idx_id,
                             hours=5.0 / 60.0, limit=600),
                run.io_bound(db.cfb_latest, self.api.env, [idx_id]),
            )
        except Exception:
            history, recent, latest = [], [], {}
        latest = latest or {}
        history = history or []
        recent = recent or []
        # 优先用 WS 实时快照，避免 DB 里还是上一秒的值
        if self.cfb_latest.get(idx_id):
            latest[idx_id] = self.cfb_latest[idx_id]
        card.clear()
        card.visible = True
        # 第一行：CF 关联状态
        sym = self._cf_sym_label(idx_id)
        with card:
            with ui.row().classes("w-full items-center gap-2 text-xs"):
                ui.icon("insights").classes("text-[var(--kd-accent)]")
                ui.label(f"CF Benchmarks · {sym} ({idx_id})").classes("font-mono kd-mut")
                ui.space()
                if latest.get(idx_id):
                    cf_val = latest[idx_id].get("value")
                    ui.label(t('最新 ${v0:,.2f}', v0=cf_val) if cf_val is not None else t('无快照')) \
                        .classes("font-mono text-[var(--kd-accent)]")
                else:
                    ui.label(t('无快照')).classes("kd-mut")
        # 第二行：目标价 + 差值（优先用 Kalshi 结构化 floor_strike）
        strike = quote.get("floor_strike")
        if strike is None:
            strike = self._cf_strike_from_ticker(ticker)
        with card:
            with ui.row().classes("w-full items-center gap-4 text-sm"):
                if strike is not None:
                    cap = quote.get("cap_strike")
                    if cap is not None and float(cap) != float(strike):
                        target = f"${strike:,.0f} – ${cap:,.0f}"
                    elif float(strike).is_integer():
                        target = f"${strike:,.0f}"
                    else:
                        target = f"${strike:,.2f}"
                    ui.label(t('🎯 目标价 {v0}', v0=target)).classes("kd-mut")
                    if latest.get(idx_id) and latest[idx_id].get("value") is not None:
                        cur = latest[idx_id]["value"]
                        diff = cur - strike
                        pct = (diff / strike * 100) if strike else 0
                        arrow = "↑" if diff > 0 else ("↓" if diff < 0 else "·")
                        sign = "+" if diff >= 0 else ""
                        color = "var(--kd-accent)" if diff < 0 else "#ef4444"
                        with ui.row().classes("items-center gap-1 font-mono"):
                            ui.label(t('差值 {v0} {v1}${v2:,.2f} ({v3}{v4:.2f}%)', v0=arrow, v1=sign, v2=abs(diff), v3=sign, v4=pct)) \
                                .style(f"color:{color}")
                            ui.label(t('CF vs 目标')).classes("text-xs kd-mut")
                else:
                    ui.label(t('（非目标价型市场）')).classes("text-xs kd-mut")
        # 第三行：达成时间指标（按 5 分钟 CF 速率推算）
        if strike is not None:
            cur_val = (latest.get(idx_id) or {}).get("value")
            stype = str(quote.get("strike_type") or "").lower()
            is_below = ("less" in stype) or ("below" in stype)
            metric = self._cf_reach_metric(
                recent, cur_val, float(strike),
                self._ts_epoch(quote.get("close_time")),
                datetime.now().timestamp(), is_below)
            if metric:
                color = ("var(--kd-accent)" if metric["ok"] else "#ef4444") \
                    if metric["ok"] is not None else "var(--kd-mut)"
                with card:
                    with ui.row().classes("w-full items-center gap-2 text-xs"):
                        ui.icon("timer").classes("text-[var(--kd-accent)]")
                        ui.label(t('达成时间')).classes("font-mono kd-mut")
                        ui.label(metric["text"]).classes("font-mono").style(f"color:{color}")
                        if metric["rate_min"] is not None:
                            ui.label(t('速率 {v0:+.2f} USD/分', v0=metric['rate_min'])) \
                                .classes("font-mono kd-mut")
        # 第四行：ECharts 曲线
        if len(history) >= 2:
            data = [[int(r["time_ms"]), float(r["value"])] for r in history
                    if r.get("time_ms") and r.get("value") is not None]
            chart_opt = {
                "grid": {"left": 60, "right": 20, "top": 10, "bottom": 28},
                "xAxis": {"type": "time",
                          "min": data[0][0] if data else None,
                          "max": data[-1][0] if data else None,
                          "axisLabel": {"fontSize": 9, "color": "#888"},
                          "axisLine": {"lineStyle": {"color": "#333"}}},
                "yAxis": {"type": "value", "scale": True,
                          "axisLabel": {"fontSize": 9, "color": "#888"},
                          "splitLine": {"lineStyle": {"color": "#222"}}},
                "series": [{
                    "type": "line",
                    "data": data,
                    "smooth": True,
                    "showSymbol": False,
                    "lineStyle": {"color": "#35e0a1", "width": 2},
                    "areaStyle": {"color": {"type": "linear", "x": 0, "y": 0, "x2": 0, "y2": 1,
                                            "colorStops": [
                                                {"offset": 0, "color": "rgba(53,224,161,0.3)"},
                                                {"offset": 1, "color": "rgba(53,224,161,0.0)"},
                                            ]}},
                }],
            }
            if strike is not None:
                chart_opt["series"].append({
                    "type": "line", "markLine": {
                        "symbol": "none",
                        "data": [{"yAxis": strike, "lineStyle": {"color": "#f59e0b", "type": "dashed"},
                                  "label": {"formatter": t('目标 ${v0:,.2f}', v0=strike),
                                            "color": "#f59e0b", "fontSize": 10}}],
                    },
                })
            with card:
                ui.echart(chart_opt).classes("w-full h-40")
        elif idx_id and not history:
            with card:
                ui.label(t('CF Benchmarks 转发层暂无数据，等 Kalshi 恢复后自动填充')) \
                    .classes("text-xs kd-mut italic")
        await self._render_cf_spread()

    async def _render_cf_spread(self) -> None:
        """更新 CF 与 Invest BTC（KXBTCPERP）的价差图，近 2 小时滚动。

        图表元素在对话框创建时只建一次，这里只原地更新 options，
        避免每次 2 秒刷新重建导致图一闪就消失。
        """
        card = self._el("cf_spread_card")
        if not card:
            return
        idx_id = self.cf_index_id_for_ticker((self._quote or {}).get("ticker", ""))
        mapping = CF_PERPS_MAP.get(idx_id or "")
        if not mapping or not self.api:
            card.visible = False
            return
        card.visible = True
        perps_ticker, mult = mapping
        rng = "2h"
        if rg := self._el("cf_spread_range"):
            rng = rg.value or "2h"
        range_hours = {"30m": 0.5, "1h": 1.0, "2h": 2.0}.get(rng, 2.0)
        range_label = {"30m": t('半小时'), "1h": t('1 小时'), "2h": t('2 小时')}.get(rng, t('2 小时'))
        if lbl := self._el("cf_spread_title"):
            lbl.set_text(t('{v0} − CF 价差（近 {v1}）', v0=perps_ticker, v1=range_label))
        # 保证 perps 订阅在跑，这样才能持续拿到 invest BTC 价格
        try:
            sub = self._perps_subscriber()
            await sub.set_tickers({perps_ticker})
            await sub.start()
        except Exception:
            pass
        now_ts = int(datetime.now().timestamp())
        since = now_ts - int(range_hours * 3600)
        perps_limit = max(1500, int(range_hours * 1500))
        cfb_limit = max(1200, int(range_hours * 1200))
        try:
            cf_rows, perps_rows = await asyncio.gather(
                run.io_bound(db.cfb_history, self.api.env, idx_id, range_hours, cfb_limit),
                run.io_bound(db.perps_trades_since, self.api.env,
                             perps_ticker, since, perps_limit),
            )
        except Exception:
            cf_rows, perps_rows = [], []
        cf_rows = cf_rows or []
        perps_rows = perps_rows or []
        cf = [(int(r["time_ms"]), float(r["value"])) for r in cf_rows
              if r.get("time_ms") and r.get("value") is not None]
        cf.sort(key=lambda x: x[0])
        pts = []
        j = 0
        for r in perps_rows:
            if r.get("price") is None or not cf:
                continue
            trade_ms = int(r["ts"]) * 1000
            while j + 1 < len(cf) and abs(cf[j + 1][0] - trade_ms) <= abs(cf[j][0] - trade_ms):
                j += 1
            if abs(cf[j][0] - trade_ms) <= 15000:
                diff = float(r["price"]) * mult - cf[j][1]
                pts.append([trade_ms, round(diff, 2)])
        latest_diff = pts[-1][1] if pts else None
        if val := self._el("cf_spread_value"):
            if latest_diff is not None:
                color = "#60a5fa" if latest_diff >= 0 else "#f97316"
                val.set_text(f"{latest_diff:+,.2f} USD")
                val.style(f"color:{color}")
            else:
                val.set_text("—")
        chart = self._el("cf_spread_chart")
        hint = self._el("cf_spread_hint")
        if len(pts) < 2:
            if hint:
                hint.set_text(t('等待 CFB 与 KXBTCPERP 同步数据（perps 已自动订阅）'))
                hint.visible = True
            if chart:
                chart.visible = False
            return
        if hint:
            hint.visible = False
        if not chart:
            return
        chart.visible = True
        opt = {
            "animationDurationUpdate": 200,
            "grid": {"left": 62, "right": 20, "top": 8, "bottom": 24},
            "tooltip": {"trigger": "axis"},
            "xAxis": {
                "type": "time", "min": since * 1000, "max": now_ts * 1000,
                "axisLabel": {"fontSize": 9, "color": "#888"},
                "axisLine": {"lineStyle": {"color": "#333"}},
            },
            "yAxis": {
                "type": "value", "scale": True, "name": t('价差 $'),
                "nameTextStyle": {"fontSize": 9, "color": "#888"},
                "axisLabel": {"fontSize": 9, "color": "#888"},
                "splitLine": {"lineStyle": {"color": "#222"}},
            },
            "series": [{
                "type": "line",
                "data": pts,
                "smooth": True,
                "showSymbol": False,
                "lineStyle": {"color": "#60a5fa", "width": 1.6},
                "areaStyle": {"color": "rgba(96,165,250,0.15)"},
                "markLine": {
                    "symbol": "none",
                    "silent": True,
                    "label": {"show": False},
                    "data": [{"yAxis": 0}],
                    "lineStyle": {"color": "#555", "type": "dashed"},
                },
            }],
        }
        chart.options.clear()
        chart.options.update(opt)
        chart.update()

    async def refresh_cf_quote_panel(self) -> None:
        """下单框内 CF 面板每 2 秒跟随 WS 实时价重绘。"""
        if not (self.api and self._quote and self.trade_dlg.value
                and self._el("cfb_card")):
            return
        snap = self._cfb_subscriber().snapshot()
        if not snap["latest"]:
            return
        changed = False
        for idx, rec in snap["latest"].items():
            val = rec.get("value")
            if val is None:
                continue
            if (self.cfb_latest.get(idx) or {}).get("value") != val:
                changed = True
            ts = rec.get("ts")
            self.cfb_latest[idx] = {
                "value": val,
                "ingested_at": datetime.fromtimestamp(ts) if ts else None,
            }
        if changed:
            await self._render_cfb_panel(self._quote)
        else:
            await self._render_cf_spread()

    def _on_action_change(self, action: str) -> None:
        best = DeskAPI.best_price(self._quote or {}, action)
        if best is not None and 0.01 <= best <= 0.99:
            self.px_input.value = round(best, 2)
        self._update_est()

    def _update_est(self) -> None:
        """手动交易下单金额预估。"""
        if not getattr(self, "est_label", None) or not getattr(self, "px_input", None):
            return
        try:
            count = int(self.qty_input.value or 0)
            price = float(self.px_input.value or 0)
            if count > 0 and price > 0:
                verb = t('支出') if str(self.act_toggle.value).startswith("buy") else t('收入')
                self.est_label.set_text(t('预计{v0} ≈ {v1}（未含手续费）', v0=verb, v1=usd(count * price)))
            else:
                self.est_label.set_text("")
        except (TypeError, ValueError):
            self.est_label.set_text("")

    # ---------- 动量手动下单辅助 ----------
    async def _detect_momentum(self, ticker: str, window_sec: int = 60,
                               algo: str = "diff") -> tuple[str, float, float]:
        """检测哪条腿在上涨 —— 使用 rolling K 算法。

        K = (P_new - P_old) / (T_new - T_old)
        K > 0 → YES 腿上涨 → buy_yes
        K < 0 → NO 腿上涨 → buy_no

        返回 (direction, k, n_trades)：
          direction: "yes" / "no" / ""（信号不足）
          k: 最新一 tick 的 K 值（同方向连续至少 2 次才返回有效值，否则 0）
          n_trades: 参与计算的成交笔数
        """
        direction, k_val, n = "", 0.0, 0
        if not (self.api and ticker):
            return direction, k_val, n

        def _fetch() -> list:
            try:
                return db.market_trades_range(
                    self.api.env, ticker, int(time.time() - 300), None, 200) or []
            except Exception:
                return []

        rows = await run.io_bound(_fetch)
        n = len(rows)
        if len(rows) < 3:
            return direction, k_val, n

        rows.sort(key=lambda r: r.get("ts", 0))
        ks: list[float] = []
        last_p = None
        last_t = None
        for r in rows:
            try:
                px = float(r["price"])
                ts = float(r.get("ts") or 0)
            except (TypeError, ValueError, KeyError):
                continue
            if last_p is None or last_t is None or ts - last_t <= 0:
                last_p, last_t = px, ts
                continue
            k = (px - last_p) / (ts - last_t)
            ks.append(k)
            last_p, last_t = px, ts

        if len(ks) < 2:
            return direction, k_val, n

        k_prev, k_curr = ks[-2], ks[-1]
        if k_prev * k_curr > 0:
            direction = "yes" if k_curr > 0 else "no"
            k_val = k_curr

        return direction, k_val, n

    @staticmethod
    def _momentum_buy_px(quote: dict, direction: str) -> Optional[float]:
        """该腿可成交的卖一价（下单瞬间的最新价）；无盘口时退化为最新成交价。"""
        action = "buy_yes" if direction == "yes" else "buy_no"
        px = DeskAPI.best_price(quote or {}, action)
        if px is None:
            last = quote.get("last")
            if last is not None:
                px = last if direction == "yes" else round(1.0 - last, 4)
        if px is None:
            return None
        try:
            px = float(px)
        except (TypeError, ValueError):
            return None
        return px if 0.01 <= px <= 0.99 else None

    @staticmethod
    def _momentum_tp_px(buy_px: float, mult: float) -> float:
        """止盈价 = 买价 × 倍率，向上取整到 0.01 且至少比买价高 0.01，上限 0.99。"""
        tp = int(buy_px * mult * 100 + 0.9999999) / 100.0
        tp = max(tp, round(buy_px + 0.01, 2))
        return min(0.99, round(tp, 2))

    @staticmethod
    def _momentum_sl_px(buy_px: float, ratio: float) -> float:
        """止损触发价 = buy_px × ratio，向下取整到 0.01，上限 buy_px - 0.01，下限 0.01。"""
        sl = int(buy_px * ratio * 100) / 100.0
        sl = min(sl, round(buy_px - 0.01, 2))
        return max(0.01, round(sl, 2))

    def _mo_side_value(self) -> str:
        """当前手动选择的买入方向；上涨腿信号不参与决定。"""
        el = self._el("mo_side_toggle")
        try:
            value = el.value if el else "yes"
        except Exception:
            value = "yes"
        return value if value in ("yes", "no") else "yes"

    def _render_momentum_panel(self) -> None:
        """输入变化时即时重绘动量面板（用已有信号快照）。"""
        self._paint_momentum(self._mo_dir, self._mo_delta, self._quote)

    def _paint_momentum(self, direction: str, k_val: float, quote: Optional[dict]) -> None:
        label = self._el("mo_dir_label")
        if not label:
            return
        has_signal = bool(direction)
        arrow = "↑" if k_val >= 0 else "↓"
        leg_name = (t('YES 上涨') if direction == "yes" else t('NO 上涨')) if has_signal else "—"
        label.set_text(t('{v0} {v1}（仅参考）', v0=leg_name, v1=arrow) if has_signal else t('无信号（仅参考）'))
        if el := self._el("mo_trend_label"):
            if has_signal:
                el.set_text(f"K={k_val:+.6f} |K|={abs(k_val):.5f}")
            else:
                el.set_text(t('连续 2 个 K 同方向即触发'))
        side = self._mo_side_value()
        buy_px = self._momentum_buy_px(quote or {}, side)
        mult_el = self._el("mo_mult_input")
        try:
            mult = float(mult_el.value if mult_el else 1.1) or 1.1
        except (TypeError, ValueError):
            mult = 1.1
        if buy_px is None:
            if el := self._el("mo_px_label"):
                el.set_text(t('买价 —（无盘口）'))
            if el := self._el("mo_tp_label"):
                el.set_text(t('止盈 —'))
            if el := self._el("mo_sl_label"):
                el.set_text(t('止损 —'))
            return
        tp = self._momentum_tp_px(buy_px, mult)
        if el := self._el("mo_px_label"):
            el.set_text(t('买价 {v0:.2f}', v0=buy_px))
        if el := self._el("mo_tp_label"):
            el.set_text(t('止盈 {v0:.2f}（{v1:.2f}×）', v0=tp, v1=mult))
        sl_enabled_el = self._el("mo_sl_checkbox")
        sl_enabled = bool(sl_enabled_el.value) if sl_enabled_el else True
        sl_ratio_el = self._el("mo_sl_ratio")
        try:
            sl_ratio = float(sl_ratio_el.value if sl_ratio_el else 0.90) or 0.90
        except (TypeError, ValueError):
            sl_ratio = 0.90
        if sl_enabled:
            sl = self._momentum_sl_px(buy_px, sl_ratio)
            if el := self._el("mo_sl_label"):
                el.set_text(t('止损价 {v0:.2f}', v0=sl))
        else:
            if el := self._el("mo_sl_label"):
                el.set_text(t('止损 —'))

    async def _refresh_momentum_panel(self) -> None:
        """每 2 秒重算 rolling K 方向与买/止盈价。"""
        if not (self.api and self._el("mo_dir_label") and self.trade_dlg.value):
            return
        ticker = self._trade_chart_ticker
        if not ticker:
            self._mo_dir, self._mo_delta = "yes", 0.0
            self._paint_momentum("yes", 0.0, None)
            return
        direction, k_val, _ = await self._detect_momentum(ticker)
        self._mo_dir, self._mo_delta = direction, k_val
        self._paint_momentum(direction, k_val, self._quote)

    async def _submit_momentum_trade(self) -> None:
        """动量下单（手动选择方向）：
          1) 下单瞬间拉最新盘口，买入价取该腿卖一价（确保能吃单）
          2) 止盈价 = 买入价 × 倍率（向上取整到 0.01）
          3) IOC 买单 → 成交后立即挂 GTC 止盈卖单
        """
        ticker = ((self.tk_select.value if self.tk_select else "") or "").strip()
        if not ticker:
            self.notify(t('请先选择市场与 ticker'), type="warning")
            return
        count = _num(self.qty_input.value)
        if not count or count < 1:
            self.notify(t('数量至少 1 张'), type="warning")
            return
        count = int(count)
        try:
            mult = float(self.mo_mult_input.value or 1.1)
        except (TypeError, ValueError):
            mult = 1.1
        if not (1.01 <= mult <= 3.0):
            self.notify(t('止盈倍率需在 1.01 ~ 3.00 之间'), type="warning")
            return
        # === 止损设置 ===
        sl_enabled = bool(self.mo_sl_checkbox.value) if self.mo_sl_checkbox is not None else True
        try:
            sl_ratio = float(self.mo_sl_ratio.value or 0.90) if self.mo_sl_ratio is not None else 0.90
        except (TypeError, ValueError):
            sl_ratio = 0.90
        sl_price = None
        if sl_enabled:
            if not (0.50 <= sl_ratio <= 0.99):
                self.notify(t('止损比例需在 0.50 ~ 0.99 之间'), type="warning")
                return
        buy_tif = self.tif_toggle.value or "immediate_or_cancel"
        sub = int(self.sub_input.value or 0)
        # === 方向由用户手动选择；上涨腿只作为参考展示 ===
        direction = self._mo_side_value()
        signal_dir, k_val, _ = await self._detect_momentum(ticker)
        self._mo_dir, self._mo_delta = signal_dir, k_val
        self._paint_momentum(signal_dir, k_val, self._quote)
        action = "buy_yes" if direction == "yes" else "buy_no"
        # === 2) 下单瞬间拉最新盘口 → 最新可成交买价 ===
        try:
            live = await run.io_bound(self.api.quote, ticker)
        except Exception as ex:
            self.notify(t('无法获取最新盘口：{v0}', v0=ex), type="negative")
            return
        status = (live or {}).get("status")
        if status and status != "active":
            self.notify(t('市场当前状态 {v0}，不可下单', v0=status), type="negative")
            return
        self._quote = live or self._quote
        buy_price = self._momentum_buy_px(live or {}, direction)
        if buy_price is None:
            self.notify(t('当前盘口没有可成交的卖价，请稍后再试'), type="warning")
            return
        if buy_price >= 0.99:
            self.notify(t('该腿卖一价已到 0.99（{v0:.2f}），无上涨空间，放弃', v0=buy_price),
                        type="warning")
            return
        # === 3) 止盈价 = 买价 × 倍率；止损价 = 买价 × 比例 ===
        sell_price = self._momentum_tp_px(buy_price, mult)
        if sell_price <= buy_price:
            self.notify(t('止盈价未高于买入价，请调高倍率'), type="warning")
            return
        if sl_enabled:
            sl_price = self._momentum_sl_px(buy_price, sl_ratio)
            if sl_price >= buy_price:
                self.notify(t('止损需低于买入价'), type="warning")
                return
        buy_side, buy_yes_px = DeskAPI.to_book(action, buy_price)
        sell_action = action.replace("buy_", "sell_")
        sell_side, sell_yes_px = DeskAPI.to_book(sell_action, sell_price)
        pnl = count * (sell_price - buy_price)
        leg_name = "YES" if direction == "yes" else "NO"
        signal_name = ("YES" if signal_dir == "yes" else "NO") if signal_dir else "—"
        tif_name = "IOC" if buy_tif == "immediate_or_cancel" else "GTC"
        lines = [
            t('【动量买入】{v0}（方向：手动 {v1}）',
              v0=t(ACTION_LABEL[action]), v1=leg_name),
            t('上涨腿参考：{v0}　K={v1:+.6f}　|K|={v2:.5f}',
              v0=signal_name, v1=k_val, v2=abs(k_val)),
            t('ticker　{v0}', v0=ticker),
            t('买入价 {v0:.2f}（最新卖一）　止盈价 {v1:.2f}（{v2:.2f}×）　数量 {v3} 张',
              v0=buy_price, v1=sell_price, v2=mult, v3=count),
        ]
        if sl_enabled and sl_price is not None:
            lines.append(t('止损价 {v0:.2f}（比例 {v1:.2f}）',
                           v0=sl_price, v1=sl_ratio))
        lines.append(t('买单 TIF {v0}　子账户 {v1}　预期毛盈亏 {v2}',
                       v0=tif_name, v1=sub, v2=usd(pnl, signed=True)))
        summary = "\n".join(lines)
        if not await self.confirm(summary):
            return
        # === 4) 挂买入单 ===
        try:
            buy_resp = await run.io_bound(
                lambda: self.api.place(ticker, buy_side, buy_yes_px, count,
                                        buy_tif, post_only=False, subaccount=sub))
        except Exception as ex:
            self._handle_place_error(ex)
            return
        buy_order_id = buy_resp.get("order_id") or ""
        if not buy_order_id:
            self.notify(t('买单响应异常：{v0}', v0=buy_resp), type="negative")
            return
        buy_filled = _num(buy_resp.get("fill_count_fp") or buy_resp.get("fill_count")) or 0.0
        if buy_filled <= 0 and buy_tif == "immediate_or_cancel":
            safe_notify(t('买单未成交：IOC 已自动撤销（确认期间盘口变化），'
                          '可重试或把 TIF 改为 GTC'), type="warning")
        else:
            safe_notify(t('买单已提交：成交 {v0:g}/{v1} 张，状态 {v2}',
                          v0=buy_filled, v1=count, v2=buy_resp.get('status') or '—'),
                        type="positive")
        # === 5) 全成交 → 立即挂止盈卖单；部分成交 → 轮询到成交再挂 ===
        async def _place_tp_if_filled():
            remaining = count
            # 给 API 一点时间让订单状态入库，然后轮询订单状态
            for _ in range(6):
                await asyncio.sleep(1.0)
                try:
                    # 只查这一单：拉全部订单默认只翻 3 页，历史订单多时会被截断
                    match = await run.io_bound(self.api.cli.get_order, buy_order_id)
                except Exception:
                    match = None
                if match:
                    remaining = _num(match.get("remaining_count_fp")
                                     or match.get("remaining_count")) or 0.0
                    status2 = match.get("status")
                    if status2 == "canceled":
                        safe_notify(t('买单被取消，跳过止盈挂单'), type="warning")
                        return
                    if status2 in ("filled", "matched") or remaining <= 0:
                        break
            remaining = max(0, int(round(remaining)))
            if remaining <= 0:
                remaining = count
            if remaining <= 0:
                return
            try:
                sell_resp = await run.io_bound(
                    lambda: self.api.place(ticker, sell_side, sell_yes_px, remaining,
                                            "good_till_canceled", post_only=True,
                                            subaccount=sub))
                sell_id = sell_resp.get("order_id") or ""
                # 保存到 self，供止损监控使用
                self._mo_tp_order_id = sell_id
                self._mo_tp_side = sell_side
                self._mo_tp_yes_px = sell_yes_px
                self._mo_tp_count = remaining
                safe_notify(t('止盈卖单已挂（GTC {v0:.2f} × {v1} 张）{v2}', v0=sell_price, v1=remaining, v2=(' order_id=' + sell_id) if sell_id else ''),
                            type="positive")
            except Exception as ex:
                self._handle_place_error(ex)

        # 清掉旧值，避免误用上一单残留
        self._mo_tp_order_id = ""

        if buy_filled + 1e-9 >= count:
            # IOC 全成交（或仅剩 <0.5 张）立即挂止盈
            await _place_tp_if_filled()
        else:
            # 部分成交（或 GTC）：后台轮询到成交后挂止盈
            asyncio.create_task(_place_tp_if_filled())

        # === 6) 启动止损监控（后台协程，等 tp_order_id 就绪后开始） ===
        if sl_enabled and sl_price is not None:
            asyncio.create_task(
                self._momentum_sl_watch(
                    ticker, direction, buy_price, sl_price, count, sub))

        self.trade_dlg.close()
        await self._after_trade()

    async def _momentum_sl_watch(self, ticker: str, direction: str,
                                  buy_price: float, sl_price: float,
                                  count: int, sub: int) -> None:
        """止损监控协程：等 tp_order_id 就绪后每秒轮询该腿 bid，跌破止损线就撤止盈、挂止损卖单。"""
        # 1) 等止盈单挂好（最多等 15 秒，买单被取消或出错时 tp_order_id 始终为空则放弃）
        tp_order_id = ""
        tp_count = count
        for _ in range(15):
            await asyncio.sleep(1.0)
            tp_order_id = getattr(self, "_mo_tp_order_id", "") or ""
            if tp_order_id:
                break
        if not tp_order_id:
            return

        safe_notify(t('止损监控启动：触发价 {v0:.2f}', v0=sl_price), type="info")

        # 2) 轮询（2 秒一次，最多约 45 轮 ≈ 90 秒）。原来 1 秒一次、且每轮都查
        #    一次挂单，一笔动量单就要发 90 多个请求，是触发 429 的主因之一。
        found = True
        for i in range(45):
            await asyncio.sleep(2.0)
            try:
                quote = await run.io_bound(self.api.quote, ticker)
            except Exception:
                quote = None

            # 取本腿 bid 价做监控
            if direction == "yes":
                leg_bid = (quote or {}).get("yes_bid")
            else:
                leg_bid = (quote or {}).get("no_bid")
            if leg_bid is None:
                leg_bid = (quote or {}).get("last")
            try:
                leg_bid_f = float(leg_bid)
            except (TypeError, ValueError):
                continue

            # 2a) 止盈先成交检测：每 3 轮（约 6 秒）查一次是否还挂在盘上
            if i % 3 == 0:
                try:
                    orders = await run.io_bound(self.api.orders, "resting", ticker)
                    found = any(
                        str(o.get("order_id") or o.get("id")) == tp_order_id
                        for o in orders)
                except Exception:
                    found = True  # 查不到则保守假设还在

            if not found:
                safe_notify(t('止盈先成交，停止止损监控'), type="info")
                return

            # 2b) 止损触发：leg_bid <= sl_price
            if leg_bid_f <= sl_price:
                safe_notify(t('止损触发：撤止盈单，挂止损卖单'), type="warning")
                # 撤止盈（可能已成交或已撤，忽略异常）
                try:
                    await run.io_bound(self.api.cancel, tp_order_id, ticker)
                except Exception:
                    pass
                # 计算止损卖单限价（市价 - 0.01）并挂 GTC
                if direction == "yes":
                    sl_bid_raw = (quote or {}).get("yes_bid")
                else:
                    sl_bid_raw = (quote or {}).get("no_bid")
                try:
                    sl_bid_f = float(sl_bid_raw) if sl_bid_raw is not None else leg_bid_f
                except (TypeError, ValueError):
                    sl_bid_f = leg_bid_f
                sl_limit = max(0.01, round(sl_bid_f - 0.01, 2))
                sell_action = f"sell_{direction}"
                sl_side, sl_yes_px = DeskAPI.to_book(sell_action, sl_limit)
                try:
                    sl_resp = await run.io_bound(
                        lambda: self.api.place(ticker, sl_side, sl_yes_px, tp_count,
                                                "good_till_canceled", post_only=False,
                                                subaccount=sub))
                    safe_notify(t('止损卖单已挂（GTC {v0:.2f} × {v1} 张）',
                                  v0=sl_limit, v1=tp_count), type="negative")
                except Exception as ex:
                    self._handle_place_error(ex)
                return

        # 超时
        return

    async def reload_quote(self) -> None:
        ticker = (self.tk_select.value or "").strip()
        if not ticker:
            self.notify(t('请先选择市场与 ticker'), type="warning")
            return
        try:
            quote = await run.io_bound(self.api.quote, ticker)
        except Exception as ex:
            self.notify(t('行情获取失败：{v0}', v0=ex), type="negative")
            return
        self._set_quote(quote)
        if getattr(self, "_trade_momentum", False):
            direction, delta, _ = await self._detect_momentum(ticker)
            self._mo_dir, self._mo_delta = direction, delta
            self._paint_momentum(direction, delta, quote)
        else:
            self._on_action_change(self.act_toggle.value)

    async def submit_trade(self) -> None:
        # === 动量模式分流（独立入口，方向/价格全自动） ===
        if getattr(self, "_trade_momentum", False):
            await self._submit_momentum_trade()
            return
        ticker = (self.tk_select.value or "").strip()
        action = self.act_toggle.value
        price = _num(self.px_input.value)
        count = _num(self.qty_input.value)
        if not ticker:
            safe_notify(t('请先选择市场与 ticker'), type="warning")
            return
        if price is None or not (0.01 <= price <= 0.99):
            safe_notify(t('价格需在 0.01 ~ 0.99 之间'), type="warning")
            return
        if not count or count < 1:
            safe_notify(t('数量至少 1 张'), type="warning")
            return
        count = int(count)
        if self.post_only.value and self.tif_toggle.value != "good_till_canceled":
            safe_notify(t('post-only 订单必须使用 GTC'), type="warning")
            return
        if action.startswith("sell"):
            p = self.pos_by_ticker.get(ticker)
            held = 0
            if p:
                held = int(p["yes_qty"] if action == "sell_yes" else p["no_qty"])
            if count > held:
                safe_notify(t('可卖数量不足：当前持仓 {v0} 张', v0=held), type="warning")
                return
        # 下单前再确认一次市场仍可交易（防止行情延迟或对话框打开期间市场已关闭）
        try:
            live = await run.io_bound(self.api.quote, ticker)
        except Exception as ex:
            safe_notify(t('无法确认市场状态：{v0}', v0=ex), type="negative")
            return
        status = (live or {}).get("status")
        if status and status != "active":
            safe_notify(t('市场当前状态 {v0}，不可下单', v0=status), type="negative")
            self._set_quote(live)
            return
        self._quote = live or self._quote
        side, yes_px = DeskAPI.to_book(action, price)
        summary = (t('{v0}\u3000{v1}\n价格 {v2:.2f}\u3000数量 {v3} 张\u3000金额 ≈ {v4}\nTIF {v5}\u3000子账户 {v6}', v0=t(ACTION_LABEL[action]), v1=ticker, v2=price, v3=count, v4=usd(count * price), v5=self.tif_toggle.value, v6=int(self.sub_input.value or 0)))
        if not await self.confirm(summary):
            return
        tif = self.tif_toggle.value
        post_only = bool(self.post_only.value) and tif == "good_till_canceled"
        sub = int(self.sub_input.value or 0)
        try:
            r = await run.io_bound(
                lambda: self.api.place(ticker, side, yes_px, count, tif, post_only, sub))
            filled = _num(r.get("fill_count_fp") or r.get("fill_count")) or 0.0
            status = r.get("status") or ("resting" if tif == "good_till_canceled" else "—")
            if filled <= 0 and tif == "immediate_or_cancel":
                # IOC 未成交会被交易所立即撤销：既不会留在挂单，也不会产生持仓
                safe_notify(t('未成交：限价没碰到对手盘，IOC 已自动撤销。'
                              '如需留在挂单里，请把 TIF 选为 GTC'), type="warning")
            else:
                safe_notify(t('已提交：成交 {v0:g}/{v1} 张，状态 {v2}',
                              v0=filled, v1=count, v2=status), type="positive")
            self.trade_dlg.close()
            await self._after_trade()
        except Exception as ex:
            msg = str(ex)
            if "insufficient_shard_balance" in msg:
                idx = (getattr(self, "_quote", None) or {}).get("exchange_index")
                where = t('（分片 {v0}）', v0=idx) if idx is not None else ""
                msg = (t('该市场所在交易分片{v0}可用余额不足，无法挂单。\n请到「交易 → 子账户」页把资金转到该分片，或先减少持仓释放资金。', v0=where))
            elif "market_inactive" in msg:
                msg = t('市场当前不可交易（可能已关闭或结算）')
            safe_notify(t('下单失败：{v0}', v0=msg), type="negative")

    async def _after_trade(self) -> None:
        """下单/撤单后的刷新：订单表立即刷新（单个请求，秒回），
        余额/持仓等其余数据放到后台补，避免用户干等全量同步。"""
        await self.refresh_orders()
        asyncio.create_task(self.refresh_all(manual=True))

    # ================= 订单详情 / 撤单 =================
    async def open_order(self, order_id: Optional[str]) -> None:
        o = self.order_by_id.get(order_id)
        if not o:
            return
        settle = None
        settle_msg = ""
        if o.get("status") in ("executed", "filled"):
            try:
                rows = await run.io_bound(db.settlements, self.api.env, o.get("ticker"))
                settle = next((x for x in rows if x.get("ticker") == o.get("ticker")), None)
                if settle is None:  # 本地没有则回源一次并落库
                    rows = await run.io_bound(self.api.settlements, o.get("ticker"))
                    if rows:
                        await run.io_bound(db.save_settlements, self.api.env, rows)
                    settle = next((x for x in rows if x.get("ticker") == o.get("ticker")), None)
                if settle is None:
                    settle_msg = t('该市场尚未结算，暂无结算记录')
            except Exception as ex:
                settle_msg = t('结算信息获取失败：{v0}', v0=ex)
        self.order_dlg.clear()
        with self.order_dlg, ui.card().classes("w-[620px] max-w-[96vw] gap-2"):
            with ui.row().classes("w-full items-center"):
                ui.label(t('订单详情')).classes("text-lg font-semibold")
                ui.space()
                ui.button(icon="close", on_click=self.order_dlg.close).props("flat round dense")
            for label, value in (
                (t('订单号'), o.get("order_id")),
                ("client_order_id", o.get("client_order_id")),
                (t('市场'), o.get("ticker")),
                (t('方向'), t(o.get("side_txt") or "")),
                (t('价格'), usd(o.get("price"))),
                (t('数量'), f"{(o.get('count') or 0):g}"),
                (t('已成交 / 剩余'), f"{(o.get('filled') or 0):g} / {(o.get('remaining') or 0):g}"),
                (t('状态'), o.get("status")),
                ("TIF", o.get("tif")),
                (t('手续费'), usd(o.get("fees"))),
                ("shard", o.get("exchange_index")),
                (t('创建时间'), fmt_ts(o.get("created"))),
            ):
                with ui.row().classes("w-full justify-between"):
                    ui.label(label).classes("text-xs kd-mut")
                    ui.label("—" if value is None else str(value)).classes("text-sm font-mono")
            if o.get("status") in ("executed", "filled"):
                ui.separator()
                ui.label(t('结算信息')).classes("text-sm font-semibold")
                if settle:
                    result = (settle.get("market_result") or "").lower()
                    result_txt = {"yes": t('YES 胜出'), "no": t('NO 胜出')}.get(result,
                                                                        result or "—")
                    payout = ((settle["yes_count"] if result == "yes" else 0.0)
                              + (settle["no_count"] if result == "no" else 0.0))
                    net = payout - settle["yes_cost"] - settle["no_cost"] - settle["fee"]
                    for label, value in (
                        (t('结算结果'), result_txt),
                        (t('结算时间'), fmt_ts(settle.get("settled_time"))),
                        (t('YES 张数 / 成本'), t('{v0:g} 张 / {v1}', v0=settle['yes_count'], v1=usd(settle['yes_cost']))),
                        (t('NO 张数 / 成本'), t('{v0:g} 张 / {v1}', v0=settle['no_count'], v1=usd(settle['no_cost']))),
                        (t('派彩'), usd(payout)),
                        (t('结算手续费'), usd(settle["fee"])),
                        (t('净盈亏'), usd(net, signed=True)),
                    ):
                        with ui.row().classes("w-full justify-between"):
                            ui.label(label).classes("text-xs kd-mut")
                            ui.label(value).classes("text-sm font-mono")
                else:
                    ui.label(settle_msg).classes("text-xs kd-mut")
            if o.get("status") == "resting":
                with ui.row().classes("w-full justify-end"):
                    self._api_btn(t('撤单'), icon="cancel",
                                  coro=lambda: self.cancel_order(o)) \
                        .props("unelevated color=negative")
        self.order_dlg.open()

    async def cancel_order(self, o: dict) -> None:
        if not await self.confirm(t('撤销订单？\n{v0}  {v1}  剩余 {v2:g} 张', v0=o.get('ticker'), v1=t(o.get('side_txt') or ''), v2=o.get('remaining') or 0)):
            return
        try:
            await run.io_bound(self.api.cancel, o.get("order_id"), o.get("ticker"))
            self.notify(t('已撤单'), type="positive")
            self.order_dlg.close()
            await self._after_trade()
        except Exception as ex:
            self.notify(t('撤单失败：{v0}', v0=ex), type="negative")

    # ================= 资金操作 =================
    async def do_transfer_sub(self) -> None:
        try:
            frm = int(self.t_from.value or 0)
            to = int(self.t_to.value or 0)
            amt = float(self.t_amt.value or 0)
            shard = self.t_shard.value
            shard = None if shard is None or shard == "" else int(shard)
        except (TypeError, ValueError):
            safe_notify(t('转账参数不合法'), type="warning")
            return
        if amt <= 0:
            safe_notify(t('金额必须大于 0'), type="warning")
            return
        if frm == to and shard is None:
            safe_notify(t('同 shard 内不能转给同一子账户'), type="warning")
            return
        text = t('子账户 {v0} → {v1}，金额 {v2}', v0=frm, v1=to, v2=usd(amt)) + (f", shard {shard}" if shard is not None else "")
        if not await self.confirm(text):
            return
        try:
            await run.io_bound(lambda: self.api.transfer_subaccounts(frm, to, amt, shard))
            safe_notify(t('转账已提交'), type="positive")
            await self.refresh_all(manual=True)
            await self.refresh_transfers()
        except Exception as ex:
            safe_notify(t('转账失败：{v0}', v0=ex), type="negative")

    async def do_transfer_shard(self) -> None:
        try:
            frm = int(self.x_from.value or 0)
            to = int(self.x_to.value or 0)
            amt = float(self.x_amt.value or 0)
        except (TypeError, ValueError):
            safe_notify(t('转账参数不合法'), type="warning")
            return
        if frm == to:
            safe_notify(t('源 shard 与目标 shard 不能相同'), type="warning")
            return
        if amt <= 0:
            safe_notify(t('金额必须大于 0'), type="warning")
            return
        src, dst = self.x_src.value, self.x_dst.value
        if not await self.confirm(t('跨 shard 转账：shard {v0} → {v1}\n金额 {v2}（{v3} → {v4}）', v0=frm, v1=to, v2=usd(amt), v3=src, v4=dst)):
            return
        try:
            r = await run.io_bound(lambda: self.api.transfer_across_shards(
                frm, to, amt, src, dst))
            tid = str((r or {}).get("transfer_id") or "")
            self.notify(t('跨 shard 转账成功：shard {v0} → {v1}，{v2}', v0=frm, v1=to, v2=usd(amt))
                        + (f" ({tid[:8]})" if tid else ""), type="positive")
            await self.refresh_all(manual=True)
            await self.refresh_transfers()
        except Exception as ex:
            self.notify(t('跨 shard 转账失败：{v0}', v0=ex), type="negative")

    async def do_create_subaccount(self) -> None:
        shard = self.new_sub_shard.value
        shard = None if shard is None or shard == "" else int(shard)
        if not await self.confirm(t('创建一个新的子账户？') + (f" (shard {shard})" if shard is not None else "")):
            return
        try:
            r = await run.io_bound(lambda: self.api.create_subaccount(shard))
            safe_notify(t('子账户已创建：{v0}', v0=r), type="positive")
            await self.refresh_all(manual=True)
        except Exception as ex:
            safe_notify(t('创建子账户失败：{v0}', v0=ex), type="negative")




@ui.page("/")
def _index() -> None:
    DeskUI().start()


def _pick_port(start: int = 8090) -> int:
    """优先用环境变量 KALSHI_DESK_PORT，否则从 8090 起找一个空闲端口。"""
    env = os.environ.get("KALSHI_DESK_PORT", "").strip()
    if env:
        return int(env)
    for port in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return start


def _asset_path(rel: str) -> str:
    """打包后资源走 sys._MEIPASS/assets/，开发态走项目根/assets/。"""
    import sys
    from pathlib import Path
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    candidate = base / "assets" / rel
    if candidate.exists():
        return str(candidate)
    # 开发态 fallback：直接用根目录的 jpg（NiceGUI 也能识别）
    if rel == "icon.ico":
        fallback = base.parent / "fish_flesh.jpg"
        if fallback.exists():
            return str(fallback)
    return str(candidate)


class _SocketIODisconnectGuard:
    """socket.io 客户端提前断开时的兜底。

    engineio 的 ASGI translate_request 在首个事件是 http/websocket.disconnect 时
    会返回空 environ，随后读取 environ['REQUEST_METHOD'] 抛 KeyError。
    这里把这种已断开的请求静默处理掉，避免日志里刷出无意义的异常堆栈。
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        started = False

        async def _send(message):
            nonlocal started
            started = True
            await send(message)

        try:
            await self.app(scope, receive, _send)
        except KeyError as exc:
            if exc.args != ("REQUEST_METHOD",) or started:
                raise
            if scope["type"] == "http":
                await send({"type": "http.response.start", "status": 400,
                            "headers": [(b"content-type", b"text/plain; charset=utf-8")]})
                await send({"type": "http.response.body", "body": b"client disconnected"})


def main() -> None:
    app.on_shutdown(ws.stop_all)
    app.add_middleware(_SocketIODisconnectGuard)
    ico = _asset_path("icon.ico")
    ui.run(title=t('Kalshi 交易工作台'), host="0.0.0.0", port=_pick_port(), dark=True,
           reload=False, show=True, reconnect_timeout=1200,
           storage_secret=store.storage_secret(), favicon=ico)
