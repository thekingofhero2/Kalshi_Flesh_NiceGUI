/* 分享卡片：纯 Canvas 绘制，无外部依赖，离线可用。
 * 卡片尺寸 1200x675（16:9），适配 X / Reddit 预览。
 */
(function () {
  const W = 1200, H = 675;
  let stats = null, labels = {};

  const C = {
    bg0: '#0a0f1e', bg1: '#16213c', grid: 'rgba(148,163,184,0.06)',
    card: 'rgba(255,255,255,0.045)', border: 'rgba(148,163,184,0.20)',
    text: '#e8edf7', mut: '#8b98b3', accent: '#38bdf8',
    up: '#22c55e', down: '#f87171', flat: '#94a3b8',
  };
  const FONT = '-apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", Roboto, sans-serif';

  function money(v, signed) {
    const n = Number(v) || 0;
    const sign = n > 0 && signed ? '+' : n < 0 ? '-' : '';
    const a = Math.abs(n);
    const s = a >= 10000 ? a.toLocaleString('en-US', { maximumFractionDigits: 0 })
                         : a.toFixed(2);
    return sign + '$' + s;
  }
  function pnlColor(v) { return v > 1e-9 ? C.up : v < -1e-9 ? C.down : C.flat; }

  function rr(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function panel(ctx, x, y, w, h) {
    rr(ctx, x, y, w, h, 16);
    ctx.fillStyle = C.card; ctx.fill();
    ctx.strokeStyle = C.border; ctx.lineWidth = 1; ctx.stroke();
  }

  function text(ctx, s, x, y, size, color, weight, align) {
    ctx.font = (weight || 400) + ' ' + size + 'px ' + FONT;
    ctx.fillStyle = color || C.text;
    ctx.textAlign = align || 'left';
    ctx.textBaseline = 'alphabetic';
    ctx.fillText(s, x, y);
  }

  function render(data, i18n) {
    stats = data || {};
    labels = i18n || {};
    const cv = document.getElementById('kd-share-canvas');
    if (!cv) return false;
    cv.width = W; cv.height = H;
    const ctx = cv.getContext('2d');

    // 背景渐变
    const g = ctx.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, C.bg0); g.addColorStop(1, C.bg1);
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    // 网格
    ctx.strokeStyle = C.grid; ctx.lineWidth = 1;
    for (let x = 0; x <= W; x += 40) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
    for (let y = 0; y <= H; y += 40) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
    // 顶部光晕
    const glow = ctx.createRadialGradient(180, -60, 0, 180, -60, 520);
    glow.addColorStop(0, 'rgba(56,189,248,0.22)'); glow.addColorStop(1, 'rgba(56,189,248,0)');
    ctx.fillStyle = glow; ctx.fillRect(0, 0, W, H);

    const P = 48;                       // 页边距
    const net = Number(stats.net) || 0;

    // 头部
    text(ctx, 'KALSHI DESK', P, 74, 30, C.text, 800);
    text(ctx, (labels.tagline || 'Trading Performance'), P, 102, 15, C.mut, 400);
    const range = (labels.range || 'Last {d} days').replace('{d}', stats.days);
    ctx.font = '600 15px ' + FONT;
    const bw = ctx.measureText(range).width + 36, bx = W - P - bw;
    rr(ctx, bx, 52, bw, 34, 17);
    ctx.fillStyle = 'rgba(56,189,248,0.14)'; ctx.fill();
    ctx.strokeStyle = 'rgba(56,189,248,0.45)'; ctx.stroke();
    text(ctx, range, bx + bw / 2, 75, 15, C.accent, 600, 'center');

    // 主卡：净盈亏 + 胜率环
    panel(ctx, P, 132, W - P * 2, 208);
    text(ctx, (labels.net || 'Net P&L').toUpperCase(), P + 32, 180, 15, C.mut, 600);
    text(ctx, money(net, true), P + 32, 262, 76, pnlColor(net), 800);

    // 已实现 / 浮动拆分，说明净盈亏的来源
    const unreal = Number(stats.unrealized) || 0;
    const real = Number(stats.realized) || 0;
    const parts = [
      (labels.realized || 'Realized') + ' ' + money(real, true),
      (labels.unrealized || 'Unrealized') + ' ' + money(unreal, true),
    ];
    let px = P + 34;
    ctx.font = '500 16px ' + FONT;
    parts.forEach((s, i) => {
      text(ctx, s, px, 300, 16, i === 0 ? C.mut : pnlColor(unreal), 500);
      px += ctx.measureText(s).width + 18;
    });
    text(ctx, (labels.settled || '{n} settled markets').replace('{n}', stats.settled || 0),
         px, 300, 16, C.mut, 400);

    // 胜率圆环
    const cx = W - P - 168, cy = 236, R = 66;
    const wr = Math.max(0, Math.min(100, Number(stats.win_rate) || 0));
    ctx.lineWidth = 16; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(148,163,184,0.18)'; ctx.stroke();
    if (wr > 0) {
      ctx.beginPath();
      ctx.arc(cx, cy, R, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * wr / 100);
      ctx.strokeStyle = wr >= 50 ? C.up : C.accent; ctx.stroke();
    }
    text(ctx, wr.toFixed(1) + '%', cx, cy + 12, 38, C.text, 800, 'center');
    text(ctx, (labels.winRate || 'Win Rate'), cx, cy + 42, 14, C.mut, 500, 'center');
    text(ctx, (stats.wins || 0) + 'W / ' + (stats.losses || 0) + 'L / ' + (stats.pushes || 0) + 'P',
         cx, cy + 104, 15, C.mut, 500, 'center');

    // 四个指标卡
    const cards = [
      { l: labels.grossProfit || 'Gross Profit', v: money(stats.gross_profit, true), c: C.up },
      { l: labels.grossLoss || 'Gross Loss', v: money(stats.gross_loss, true), c: C.down },
      { l: labels.profitFactor || 'Profit Factor',
        v: stats.profit_factor == null ? '—' : Number(stats.profit_factor).toFixed(2), c: C.accent },
      { l: labels.volume || 'Volume', v: money(stats.volume), c: C.text },
    ];
    const cw = (W - P * 2 - 18 * 3) / 4, ch = 132, cy2 = 362;
    cards.forEach((k, i) => {
      const x = P + i * (cw + 18);
      panel(ctx, x, cy2, cw, ch);
      text(ctx, k.l, x + 22, cy2 + 42, 14, C.mut, 600);
      text(ctx, k.v, x + 22, cy2 + 92, 36, k.c, 700);
    });

    // 底部信息条
    const fy = 530;
    const foot = [
      [labels.trades || 'Trades', String(stats.fills || 0)],
      [labels.contracts || 'Contracts', String(Math.round(stats.contracts || 0))],
      [labels.fees || 'Fees', money(stats.fees)],
      [labels.balance || 'Balance', money(stats.balance)],
      [labels.positions || 'Open Positions', String(stats.positions || 0)],
    ];
    const fw = (W - P * 2) / foot.length;
    foot.forEach((f, i) => {
      const x = P + i * fw;
      text(ctx, f[0], x, fy, 13, C.mut, 600);
      text(ctx, f[1], x, fy + 32, 24, C.text, 700);
    });

    // 最佳 / 最差 + 页脚
    const best = stats.best, worst = stats.worst;
    if (best) text(ctx, (labels.best || 'Best') + '  ' + best.ticker + '  ' + money(best.net, true),
                   P, 610, 14, C.up, 500);
    if (worst) text(ctx, (labels.worst || 'Worst') + '  ' + worst.ticker + '  ' + money(worst.net, true),
                    P, 634, 14, C.down, 500);
    text(ctx, stats.generated_at || '', W - P, 610, 13, C.mut, 400, 'right');
    text(ctx, labels.watermark || 'Shared from Kalshi Desk', W - P, 634, 13, C.mut, 400, 'right');
    return true;
  }

  function canvas() { return document.getElementById('kd-share-canvas'); }

  function filename() {
    return 'kalshi-desk-' + (stats && stats.days ? stats.days + 'd' : 'stats') + '.png';
  }

  function download() {
    const cv = canvas();
    if (!cv) return;
    const a = document.createElement('a');
    a.download = filename();
    a.href = cv.toDataURL('image/png');
    a.click();
  }

  async function copyImage() {
    const cv = canvas();
    if (!cv) return false;
    if (!navigator.clipboard || !window.ClipboardItem) return false;
    const blob = await new Promise(res => cv.toBlob(res, 'image/png'));
    await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
    return true;
  }

  function shareText() {
    const net = money(stats && stats.net, true);
    const wr = (Number(stats && stats.win_rate) || 0).toFixed(1);
    const body = (labels.tweet || 'My Kalshi performance: {net} net P&L, {wr}% win rate (last {d} days).')
      .replace('{net}', net).replace('{wr}', wr).replace('{d}', (stats && stats.days) || 30);
    return body + '\n\n-- by Kalshi_Flesh_NiceGUI from Github';
  }

  /** 系统分享：把 PNG 作为文件交给系统分享面板（移动端可直达 X/Reddit App）。
   *  仅当浏览器支持分享文件时返回结果，否则返回 false 交给旧的发帖页流程。 */
  async function nativeShare(txt) {
    if (!navigator.share || !canvas()) return false;
    const blob = await new Promise(res => canvas().toBlob(res, 'image/png'));
    if (!blob) return false;
    const file = new File([blob], filename(), { type: 'image/png' });
    if (!navigator.canShare || !navigator.canShare({ files: [file] })) return false;
    try {
      await navigator.share({ text: txt, files: [file] });
      return 'shared';
    } catch (e) {
      return e && e.name === 'AbortError' ? 'abort' : false;
    }
  }

  async function post(platform) {
    const txt = shareText();
    const native = await nativeShare(txt);
    if (native) return native;
    let copied = false;
    try { copied = await copyImage(); } catch (e) { copied = false; }
    if (!copied) download();                 // 剪贴板不可用时退回下载
    const url = platform === 'reddit'
      ? 'https://www.reddit.com/submit?title=' + encodeURIComponent(txt) + '&type=TEXT'
      : 'https://twitter.com/intent/tweet?text=' + encodeURIComponent(txt);
    window.open(url, '_blank', 'noopener,width=900,height=700');
    return copied ? 'copied' : 'downloaded';
  }

  window.KDShare = { render, download, copyImage, post, shareText };
})();
