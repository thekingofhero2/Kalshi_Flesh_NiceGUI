<h1 align="center">KALSHI_FLESH</h1>

<p align="center">
  <b>Only the middle of the move — never the tail.</b> A locally-run Kalshi account management and trading workstation built with NiceGUI.<br>
  English | <a href="#简体中文">简体中文</a>
</p>

<img src="fish_flesh.jpg" alt="kalshi_flesh" width="100%">

---

## English

### 1. Philosophy: Eat the Fish Body

Every move has three parts:

| Phase | What it looks like | What we do |
| --- | --- | --- |
| Fish head | Just starting, direction unconfirmed, fake breakouts everywhere | Wait — no guessing |
| **Fish body** | Trend confirmed, price advancing through the middle, best risk/reward | **Trade only this part** |
| Fish tail | Near settlement, price pinned at 0/100, winner-takes-all, settlement risk | Exit — never gamble on the outcome |

On Kalshi binary markets the price *is* the probability (0.01–0.99 USD), resolving to 0 or 1 at expiry. **"Eating the fish body" means: don't bet on the final result, just capture the middle of the move.**

- Enter only after the direction is confirmed — no bottom-fishing, no top-picking.
- Place a take-profit right away and bank the move by multiplier — don't take the last bite.
- Stop-loss is enabled by default: when it breaks, get out; never hold and hope.
- Never carry a position into settlement — leave the tail to someone else.

### 2. Features

- **Overview**: available balance, exposure, realized / unrealized P&L, subaccount & shard breakdown from the latest local snapshot.
- **Manual trading**: pick category / frequency / market / ticker, then watch the live order book, per-second trade flow, standalone moving averages and the BRTI 15-minute candles (aligned with `KXBTC15M` settlement windows). Buy YES / sell YES / buy NO / sell NO, close positions, IOC / GTC, Post Only (with GTC), subaccounts.
- **Momentum trading (eat the fish body)**: direction chosen manually, configurable take-profit multiplier and stop-loss ratio; buys at the best ask, then automatically places a GTC take-profit sell order after the fill; a per-second stop-loss monitor watches the bid and cancels the take-profit and sends a stop-loss sell order when the line breaks.
- **Analytics**: last-30-day fills and settled P&L with win rate / profit factor, plus per-ticker volume by price level and per-second distribution.
- **Share performance**: a 1200×675 Canvas 2D performance card — copy, download, or send to X / Reddit via the system share sheet, with an attribution line appended to the text.
- **Settings**: market data sync, connection management, SOCKS5 proxy, user permissions.
- **Local-first**: WebSocket realtime data persisted to a local DuckDB database; credentials and data never leave your machine.
- **Market whitelist**: only the BTC 15-minute series (`KXBTC15M`) is enabled by default; all other categories are hidden in the UI.

### 3. Quick Start

Requires Python 3.10+ (NiceGUI 3.14); works on Windows / macOS / Linux.

```bash
# 1. Install dependencies
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# 2. Run (a browser opens automatically; first free port from 8090 is used — set KALSHI_DESK_PORT to override)
python main.py
# or: python -m kalshi_desk
```

Package a standalone executable (run on the target OS — PyInstaller cannot cross-compile):

```bash
python build.py            # auto-detect the current OS
python build.py --clean    # clean build/ and dist/ before packaging
```

Artifacts: `dist/KalshiDesk.exe` (Windows), `dist/KalshiDesk.app` (macOS), `dist/KalshiDesk` (Linux).

### 4. Loading Your Key & Signing In

1. Sign in with a local account on first launch: default `admin / admin` — change the password and add read-only or admin users in *Settings → Users*.
2. On the connect page, upload your **Kalshi API private key (.pem)** and enter the **Key ID** (generated when you create the API key in the Kalshi dashboard).
3. The app always connects to the **Kalshi production environment**; configure a SOCKS5 proxy first if your network requires one.
4. The private key is stored only in `data/key.pem` locally and never sent to any third party. When packaged, `data/` is created next to the executable so you can move everything together.

### 5. Manual Trading

1. Open *Trade*, filter by category / frequency, then choose a market (series) and ticker — quotes load automatically.
2. Watch live bid/ask, per-second trades (above the zero axis = aggressive buying of YES), moving averages and BRTI 15-minute candles.
3. In the *Order / Close* panel, choose the action, price, quantity and subaccount; pick IOC / GTC and Post Only as needed.
4. Orders, fills and positions refresh in realtime; select a position row to close it directly.
5. The action column comes first in the orders table, and `resting` orders can be cancelled with one click.

### 6. Momentum Trading (Eat the Fish Body)

1. In *Trade*, click **Momentum** at the top of the positions section, then pick the market (series) and ticker in the dialog (entering from a selected position row works too).
2. The panel shows the "up-leg" reference direction and rolling trend (reference only — it never places orders).
3. Manually choose the side (buy YES / buy NO), take-profit multiplier (1.01–3.00, default 1.10), whether to enable stop-loss (on by default; ratio 0.50–0.99, default 0.90), quantity, subaccount and TIF.
4. Click **Momentum Buy**:
   - the latest order book is fetched at submit time; the entry price is that leg's best ask;
   - take-profit = entry × multiplier (rounded up to 0.01, capped at 0.99);
   - a GTC take-profit sell order is placed as soon as the buy fills; partial fills are polled until complete.
5. Stop-loss monitor: the bid is checked every second; if it falls below the stop line (entry × ratio, rounded down), the take-profit order is cancelled and a GTC stop-loss sell order is placed at market − 0.01. If the take-profit fills first, monitoring ends automatically.
6. Discipline: take the body and leave — never carry the position into settlement.

### 7. Data & Security

- `data/` holds `key.pem` (API private key), `session.json` (login session), `config.json` (settings) and the DuckDB database files.
- Everything stays on the local machine; no third-party services are involved.
- Disclaimer: this tool is a local account-management and order-execution aid only. It does not provide investment advice; all trading profits, losses and risks are the user's own responsibility.

### 8. Donate

If it helps you catch the fish body, you're welcome to support further development:

- **Supporter**: <https://qiaojianpanda.gumroad.com/l/wjkjyz>

---

## 简体中文

### 一、理念：吃鱼身

一条行情分三段：

| 阶段 | 特征 | 我们的选择 |
| --- | --- | --- |
| 鱼头 | 刚启动，方向未确认，容易被假突破骗进反向 | 等待，不猜 |
| **鱼身** | 趋势已确认，价格从低位向中段推进，空间最大、确定性最高 | **只做这一段** |
| 鱼尾 | 临近结算，价格挤在 0/100 附近，赢家通吃、赔率极差，还带着结算风险 | 离场，不赌结果 |

在 Kalshi 的二元市场里，价格就是概率（0.01 ~ 0.99 美元），到点结算为 0 或 1。**"吃鱼身"意味着不押注最终结果，只赚中间这段价差**：

- 方向确认后才进场，不抄底、不摸顶；
- 进场即挂止盈，按倍率落袋，不吃最后一口；
- 止损默认开启，破位立刻走，不扛单；
- 任何仓位都不留到结算——鱼尾留给别人。

### 二、核心功能

- **账户概览**：可用余额、敞口、已实现 / 浮动盈亏、子账户与 shard 分布，读取本地最新快照。
- **手动交易**：选择分类 / 周期 / 市场 / ticker 后查看实时盘口、逐秒成交流、独立均线、BRTI 15 分钟 K 线（与 KXBTC15M 结算窗口对齐）；支持买 YES / 卖 YES / 买 NO / 卖 NO、平仓、IOC / GTC、Post Only（配合 GTC）、子账户。
- **动量交易（吃鱼身）**：方向手动选择，止盈倍率与止损比例可调；按卖一价买入，成交后自动挂 GTC 止盈卖单；止损监控每秒轮询该腿 bid，跌破止损线自动撤止盈并挂止损卖单。
- **分析**：近 30 天成交与已结算盈亏、胜率 / 盈亏比等指标，以及单 ticker 成交量价格档与每秒分布。
- **分享绩效**：Canvas 2D 生成 1200×675 绩效卡片，可复制 / 下载 / 通过系统分享面板发到 X、Reddit，文字末尾自动带出处。
- **系统设置**：行情同步、连接管理、SOCKS5 代理、用户权限。
- **本地优先**：WebSocket 实时数据 + 本地 DuckDB 落盘，凭据与数据全部留在本机。
- **市场白名单**：默认只开放 BTC 15 分钟系列（`KXBTC15M`），其他品类在界面上统一隐藏。

### 三、快速开始

环境要求：Python 3.10+（NiceGUI 3.14），Windows / macOS / Linux 均可。

```bash
# 1. 安装依赖
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# 2. 启动（会自动打开浏览器，默认从 8090 起找空闲端口，可用 KALSHI_DESK_PORT 指定）
python main.py
# 或者：python -m kalshi_desk
```

打包为单文件可执行程序（必须在目标系统上执行，PyInstaller 不支持交叉编译）：

```bash
python build.py            # 自动识别当前系统
python build.py --clean    # 打包前清理 build/ 与 dist/
```

产物：Windows `dist/KalshiDesk.exe`，macOS `dist/KalshiDesk.app`，Linux `dist/KalshiDesk`。

### 四、加载 Key 与登录

1. 首次启动后使用本地账户登录：默认 `admin / admin`，登录后请在「系统设置 → 用户管理」修改密码、新增只读或管理员账户。
2. 在连接页上传 **Kalshi API 私钥（.pem）** 并填写 **Key ID**（在 Kalshi 控制台创建 API Key 时生成）。
3. 程序固定连接 **Kalshi 生产环境**；如网络需要，可填写 SOCKS5 代理后再连接。
4. 私钥只保存在本机 `data/key.pem`，不会发送到任何第三方。打包运行时 `data/` 目录生成在可执行文件同级，便于便携迁移。

### 五、手动交易

1. 进入「交易」页，按分类 / 周期筛选，选择市场（系列）与 ticker，行情自动加载。
2. 观察实时买卖价、逐秒成交（0 轴上方为主动买 YES）、均线与 BRTI 15 分钟 K 线。
3. 在「下单 / 平仓」面板选择动作、价格、数量、子账户，按需选择 IOC / GTC 与 Post Only。
4. 提交后订单、成交、持仓列表实时刷新；持仓表可直接选中并平仓。
5. 订单列表的操作列在最前，`resting` 状态的订单可一键撤单。

### 六、动量交易（吃鱼身）

1. 在「交易」页持仓区顶部点「动量交易」，在弹窗中选择市场（系列）与 ticker（选中持仓行后从该行进入亦可）。
2. 面板显示"上涨腿参考"方向与滚动趋势（仅作参考，不参与下单）。
3. 手动选择买入方向（买 YES / 买 NO）、止盈倍率（1.01 ~ 3.00，默认 1.10）、是否启用止损（默认启用，比例 0.50 ~ 0.99，默认 0.90）、数量、子账户、TIF。
4. 点「动量买入」：
   - 下单瞬间拉最新盘口，买入价取该腿卖一价；
   - 止盈价 = 买入价 × 倍率（向上取整到 0.01，上限 0.99）；
   - 成交后立即挂 GTC 止盈卖单；部分成交时后台轮询，全成交后再挂。
5. 止损监控：每秒检查该腿 bid，跌破止损线（买入价 × 比例，向下取整）即撤止盈并挂 GTC 止损卖单（限价 = 市价 − 0.01）；若止盈先成交，监控自动结束。
6. 纪律：到位就走，不留仓到结算——这就是"吃鱼身"。

### 七、数据与安全

- `data/` 下保存：`key.pem`（API 私钥）、`session.json`（登录会话）、`config.json`（配置）、DuckDB 数据库文件。
- 全部数据仅限本机，不经过任何第三方服务。
- 免责声明：本工具仅用于本地账户管理与交易执行辅助，不构成任何投资建议；交易产生的盈亏与风险由使用者自行承担。

### 八、打赏

如果它帮你吃到了鱼身，欢迎支持后续开发：

- **Supporter**: <https://qiaojianpanda.gumroad.com/l/wjkjyz>
