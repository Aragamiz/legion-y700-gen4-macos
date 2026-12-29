# SPDX-License-Identifier: BSD-2-Clause-Patent
"""HTML/CSS/JS assets for the Lenovo Legion Y700 Gen 4 (TB322FC / elden) graphical wizard.

Built with zero external dependencies (offline-ready, self-contained) following modern web
standards: native <dialog> confirmations, system light/dark color-scheme with fallbacks,
high-contrast accent-color form controls with @supports fallbacks, and accessible labels.
"""
from __future__ import annotations

import json


def render_gui_html(*, session_token: str, release_tag: str) -> str:
    """Render the self-contained step-by-step wizard page with an injected per-session token."""
    token_json = json.dumps(session_token)
    tag_json = json.dumps(release_tag)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <title>联想拯救者 Y700 四代 · 图形化安装向导</title>
  <style>
    :root {{
      /* MANDATORY: Let native controls, scrollbars, and dialogs match system theme */
      color-scheme: light dark;

      --bg-light: #f4f6fb;
      --bg-dark: #0f131b;
      --surface-light: #ffffff;
      --surface-dark: #181e2a;
      --surface-2-light: #eef2f9;
      --surface-2-dark: #21293a;
      --border-light: #d7dfec;
      --border-dark: #2e394e;
      --text-light: #161d2b;
      --text-dark: #edf2fb;
      --muted-light: #52607a;
      --muted-dark: #99a8c2;

      /* High-contrast brand accent (>= 4.5:1 on both surfaces to avoid Safari/Chrome checkmark contrast issues) */
      --accent-light: #1a56db;
      --accent-dark: #60a5fa;
      --accent-ink-light: #ffffff;
      --accent-ink-dark: #091426;

      --ok-light: #15803d;
      --ok-dark: #4ade80;
      --ok-bg-light: #e8f8ee;
      --ok-bg-dark: #132a1e;

      --warn-light: #b45309;
      --warn-dark: #fbbf24;
      --warn-bg-light: #fef3c7;
      --warn-bg-dark: #2e220f;

      --danger-light: #b91c1c;
      --danger-dark: #f87171;
      --danger-bg-light: #fee2e2;
      --danger-bg-dark: #321619;

      --bg: var(--bg-light);
      --surface: var(--surface-light);
      --surface-2: var(--surface-2-light);
      --border: var(--border-light);
      --text: var(--text-light);
      --muted: var(--muted-light);
      --accent: var(--accent-light);
      --accent-ink: var(--accent-ink-light);
      --ok: var(--ok-light);
      --ok-bg: var(--ok-bg-light);
      --warn: var(--warn-light);
      --warn-bg: var(--warn-bg-light);
      --danger: var(--danger-light);
      --danger-bg: var(--danger-bg-light);

      --seg-android: #16a34a;
      --seg-linux: #7c3aed;
      --seg-shared: #d97706;
      --seg-macos: #2563eb;

      --radius: 14px;
      --radius-sm: 10px;
      --shadow: 0 8px 28px rgba(15, 23, 42, 0.08);
      accent-color: var(--accent);
    }}

    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: var(--bg-dark);
        --surface: var(--surface-dark);
        --surface-2: var(--surface-2-dark);
        --border: var(--border-dark);
        --text: var(--text-dark);
        --muted: var(--muted-dark);
        --accent: var(--accent-dark);
        --accent-ink: var(--accent-ink-dark);
        --ok: var(--ok-dark);
        --ok-bg: var(--ok-bg-dark);
        --warn: var(--warn-dark);
        --warn-bg: var(--warn-bg-dark);
        --danger: var(--danger-dark);
        --danger-bg: var(--danger-bg-dark);
        --shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
      }}
    }}

    @supports (color: light-dark(white, black)) {{
      :root {{
        --bg: light-dark(var(--bg-light), var(--bg-dark));
        --surface: light-dark(var(--surface-light), var(--surface-dark));
        --surface-2: light-dark(var(--surface-2-light), var(--surface-2-dark));
        --border: light-dark(var(--border-light), var(--border-dark));
        --text: light-dark(var(--text-light), var(--text-dark));
        --muted: light-dark(var(--muted-light), var(--muted-dark));
        --accent: light-dark(var(--accent-light), var(--accent-dark));
        --accent-ink: light-dark(var(--accent-ink-light), var(--accent-ink-dark));
        --ok: light-dark(var(--ok-light), var(--ok-dark));
        --ok-bg: light-dark(var(--ok-bg-light), var(--ok-bg-dark));
        --warn: light-dark(var(--warn-light), var(--warn-dark));
        --warn-bg: light-dark(var(--warn-bg-light), var(--warn-bg-dark));
        --danger: light-dark(var(--danger-light), var(--danger-dark));
        --danger-bg: light-dark(var(--danger-bg-light), var(--danger-bg-dark));
      }}
    }}

    * {{ box-sizing: border-box; }}

    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.55;
      accent-color: var(--accent);
      min-height: 100vh;
    }}

    .shell {{
      max-width: 980px;
      margin: 0 auto;
      padding: 20px 20px 56px;
    }}

    /* Header */
    .topbar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 18px;
    }}

    .brand {{
      display: flex;
      align-items: center;
      gap: 12px;
    }}

    .brand-mark {{
      width: 44px;
      height: 44px;
      border-radius: 12px;
      background: linear-gradient(135deg, #2563eb, #0ea5e9);
      color: #fff;
      display: grid;
      place-items: center;
      font-weight: 800;
      font-size: 18px;
      letter-spacing: -0.03em;
      box-shadow: 0 6px 18px rgba(37, 99, 235, 0.28);
      flex-shrink: 0;
    }}

    .brand h1 {{
      margin: 0;
      font-size: 19px;
      font-weight: 700;
      line-height: 1.25;
    }}

    .brand p {{
      margin: 2px 0 0;
      font-size: 13px;
      color: var(--muted);
    }}

    .topbar-actions {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }}

    .pill {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 11px;
      border-radius: 999px;
      font-size: 12.5px;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
    }}

    .pill.ok {{
      background: var(--ok-bg);
      color: var(--ok);
      border-color: color-mix(in srgb, var(--ok) 35%, transparent);
    }}

    .pill.warn {{
      background: var(--warn-bg);
      color: var(--warn);
      border-color: color-mix(in srgb, var(--warn) 35%, transparent);
    }}

    .pill.danger {{
      background: var(--danger-bg);
      color: var(--danger);
      border-color: color-mix(in srgb, var(--danger) 35%, transparent);
    }}

    .dot {{
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: currentColor;
      display: inline-block;
    }}

    /* Stepper */
    .stepper {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 10px;
      margin-bottom: 18px;
    }}

    .step-chip {{
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 12px 14px;
      border-radius: var(--radius-sm);
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--muted);
      cursor: pointer;
      text-align: left;
      transition: border-color 0.15s ease, transform 0.15s ease, background 0.15s ease;
      font: inherit;
    }}

    .step-chip:hover {{
      border-color: var(--accent);
    }}

    .step-chip.active {{
      border-color: var(--accent);
      background: color-mix(in srgb, var(--accent) 10%, var(--surface));
      color: var(--text);
      font-weight: 600;
    }}

    .step-chip.done {{
      color: var(--ok);
      border-color: color-mix(in srgb, var(--ok) 45%, var(--border));
    }}

    .step-num {{
      width: 26px;
      height: 26px;
      border-radius: 50%;
      display: grid;
      place-items: center;
      font-size: 13px;
      font-weight: 700;
      background: var(--surface-2);
      color: inherit;
      flex-shrink: 0;
    }}

    .step-chip.active .step-num {{
      background: var(--accent);
      color: var(--accent-ink);
    }}

    .step-chip.done .step-num {{
      background: var(--ok);
      color: #fff;
    }}

    .step-title {{
      font-size: 13.5px;
      line-height: 1.25;
    }}

    .step-sub {{
      font-size: 11.5px;
      color: var(--muted);
      font-weight: 400;
    }}

    /* Main Card */
    .panel {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 24px;
      box-shadow: var(--shadow);
    }}

    .panel-head {{
      margin-bottom: 18px;
    }}

    .panel-head h2 {{
      margin: 0 0 4px;
      font-size: 20px;
      font-weight: 700;
    }}

    .panel-head p {{
      margin: 0;
      color: var(--muted);
      font-size: 14px;
    }}

    .hidden {{ display: none !important; }}

    /* Cards Grid */
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 14px;
    }}

    .grid-3 {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
    }}

    @media (max-width: 740px) {{
      .stepper {{ grid-template-columns: repeat(2, 1fr); }}
      .grid-2, .grid-3 {{ grid-template-columns: 1fr; }}
    }}

    .choice-card {{
      position: relative;
      display: flex;
      flex-direction: column;
      gap: 8px;
      padding: 16px;
      border-radius: var(--radius-sm);
      border: 2px solid var(--border);
      background: var(--surface);
      color: var(--text);
      text-align: left;
      cursor: pointer;
      font: inherit;
      transition: border-color 0.15s ease, background 0.15s ease, transform 0.12s ease;
    }}

    .choice-card:hover {{
      border-color: var(--accent);
      transform: translateY(-1px);
    }}

    .choice-card.selected {{
      border-color: var(--accent);
      background: color-mix(in srgb, var(--accent) 8%, var(--surface));
    }}

    .choice-card .badge {{
      align-self: flex-start;
      font-size: 11.5px;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 999px;
      background: var(--ok-bg);
      color: var(--ok);
    }}

    .choice-card .badge.info {{
      background: color-mix(in srgb, var(--accent) 14%, var(--surface));
      color: var(--accent);
    }}

    .choice-card .badge.warn {{
      background: var(--warn-bg);
      color: var(--warn);
    }}

    .choice-card h3 {{
      margin: 0;
      font-size: 16px;
      font-weight: 700;
    }}

    .choice-card p {{
      margin: 0;
      font-size: 13px;
      color: var(--muted);
    }}

    .choice-card ul {{
      margin: 4px 0 0;
      padding-left: 18px;
      font-size: 12.5px;
      color: var(--muted);
    }}

    /* Info boxes */
    .callout {{
      border-radius: var(--radius-sm);
      padding: 13px 15px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      font-size: 13.5px;
      margin-bottom: 14px;
    }}

    .callout.ok {{
      background: var(--ok-bg);
      border-color: color-mix(in srgb, var(--ok) 35%, transparent);
    }}

    .callout.warn {{
      background: var(--warn-bg);
      border-color: color-mix(in srgb, var(--warn) 35%, transparent);
    }}

    .callout.danger {{
      background: var(--danger-bg);
      border-color: color-mix(in srgb, var(--danger) 35%, transparent);
    }}

    .callout strong {{ display: inline-block; margin-bottom: 2px; }}

    /* Form Controls */
    .section {{
      border: 1px solid var(--border);
      border-radius: var(--radius-sm);
      padding: 16px;
      margin-bottom: 14px;
      background: var(--surface);
    }}

    .section h3 {{
      margin: 0 0 10px;
      font-size: 15px;
      font-weight: 700;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }}

    .field {{
      margin-bottom: 12px;
    }}

    .field:last-child {{ margin-bottom: 0; }}

    .field label {{
      display: block;
      font-size: 13.5px;
      font-weight: 600;
      margin-bottom: 5px;
    }}

    .field .hint {{
      font-size: 12px;
      color: var(--muted);
      margin-top: 4px;
    }}

    .input-row {{
      display: flex;
      gap: 8px;
      align-items: center;
    }}

    input[type="text"], input[type="password"], select {{
      width: 100%;
      padding: 9px 12px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      font: inherit;
      font-size: 13.5px;
    }}

    input[type="text"]:focus, input[type="password"]:focus, select:focus {{
      outline: 2px solid var(--accent);
      outline-offset: 1px;
    }}

    .check-label {{
      display: flex;
      align-items: flex-start;
      gap: 9px;
      font-size: 13.5px;
      cursor: pointer;
      margin: 8px 0;
    }}

    .check-label input[type="checkbox"],
    .check-label input[type="radio"] {{
      margin-top: 3px;
      width: 16px;
      height: 16px;
      flex-shrink: 0;
      accent-color: var(--accent);
    }}

    /* Buttons */
    .btn {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      padding: 9px 15px;
      border-radius: 9px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      font: inherit;
      font-size: 13.5px;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      transition: background 0.12s ease, border-color 0.12s ease, opacity 0.12s ease;
    }}

    .btn:hover:not(:disabled) {{
      border-color: var(--accent);
      background: var(--surface-2);
    }}

    .btn:disabled {{
      opacity: 0.52;
      cursor: not-allowed;
    }}

    .btn.primary {{
      background: var(--accent);
      color: var(--accent-ink);
      border-color: var(--accent);
    }}

    .btn.primary:hover:not(:disabled) {{
      filter: brightness(1.06);
      background: var(--accent);
    }}

    .btn.danger {{
      background: var(--danger);
      color: #fff;
      border-color: var(--danger);
    }}

    .btn.sm {{
      padding: 6px 11px;
      font-size: 12.5px;
    }}

    .footer-nav {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      margin-top: 20px;
      padding-top: 16px;
      border-top: 1px solid var(--border);
    }}

    /* Storage Bar & Sliders */
    .storage-bar {{
      display: flex;
      height: 28px;
      border-radius: 999px;
      overflow: hidden;
      background: var(--surface-2);
      border: 1px solid var(--border);
      margin: 12px 0 10px;
    }}

    .storage-seg {{
      display: flex;
      align-items: center;
      justify-content: center;
      color: #fff;
      font-size: 11.5px;
      font-weight: 700;
      white-space: nowrap;
      overflow: hidden;
      transition: width 0.18s ease;
    }}

    .seg-android {{ background: var(--seg-android); }}
    .seg-linux {{ background: var(--seg-linux); }}
    .seg-shared {{ background: var(--seg-shared); }}
    .seg-macos {{ background: var(--seg-macos); }}

    .legend {{
      display: flex;
      flex-wrap: wrap;
      gap: 14px;
      font-size: 13px;
      margin-bottom: 14px;
    }}

    .legend-item {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }}

    .swatch {{
      width: 11px;
      height: 11px;
      border-radius: 3px;
      display: inline-block;
    }}

    .slider-row {{
      display: grid;
      grid-template-columns: 150px 1fr 110px;
      align-items: center;
      gap: 12px;
      margin-bottom: 10px;
    }}

    @media (max-width: 640px) {{
      .slider-row {{ grid-template-columns: 1fr; gap: 4px; }}
    }}

    input[type="range"] {{
      width: 100%;
      accent-color: var(--accent);
      cursor: pointer;
    }}

    /* Fallback for older browsers without accent-color support (Modern Web Guidance) */
    @supports not (accent-color: auto) {{
      input[type="range"] {{
        -webkit-appearance: none;
        appearance: none;
        background: transparent;
      }}
      input[type="range"]::-webkit-slider-runnable-track {{
        height: 8px;
        border-radius: 4px;
        background: var(--border);
      }}
      input[type="range"]::-webkit-slider-thumb {{
        -webkit-appearance: none;
        height: 18px;
        width: 18px;
        border-radius: 50%;
        background: var(--accent);
        margin-top: -5px;
      }}
    }}

    /* Progress & Logs */
    progress {{
      width: 100%;
      height: 12px;
      accent-color: var(--accent);
    }}

    pre.logbox {{
      color-scheme: dark;
      accent-color: var(--accent);
      background: #0d1117;
      color: #dbe7f7;
      border: 1px solid #263144;
      border-radius: var(--radius-sm);
      padding: 12px 14px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 12px;
      line-height: 1.5;
      max-height: 300px;
      overflow: auto;
      white-space: pre-wrap;
      word-break: break-word;
      margin: 10px 0 0;
    }}

    .kv-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 10px;
      margin-bottom: 12px;
    }}

    .kv-card {{
      padding: 11px 13px;
      border-radius: var(--radius-sm);
      border: 1px solid var(--border);
      background: var(--surface-2);
    }}

    .kv-card .k {{
      font-size: 12px;
      color: var(--muted);
    }}

    .kv-card .v {{
      font-size: 14px;
      font-weight: 700;
      margin-top: 2px;
      word-break: break-word;
    }}

    /* Native Modal Dialogs (Modern Web Guidance: overscroll-behavior: contain on dialog & backdrop) */
    dialog {{
      border: 1px solid var(--border);
      border-radius: var(--radius);
      background: var(--surface);
      color: var(--text);
      max-width: min(560px, calc(100vw - 32px));
      width: 100%;
      padding: 22px;
      box-shadow: 0 24px 64px rgba(0, 0, 0, 0.35);
      overscroll-behavior: contain;
    }}

    dialog::backdrop {{
      background: rgba(8, 12, 22, 0.62);
      backdrop-filter: blur(3px);
      overscroll-behavior: contain;
    }}

    dialog h3 {{
      margin: 0 0 8px;
      font-size: 18px;
    }}

    .dialog-actions {{
      display: flex;
      justify-content: flex-end;
      gap: 10px;
      margin-top: 18px;
    }}

    details summary {{
      cursor: pointer;
      font-size: 13.5px;
      font-weight: 600;
      color: var(--accent);
      user-select: none;
    }}

    .preset-pills {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 12px;
    }}

    .edl-steps {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
      margin: 10px 0;
    }}

    @media (max-width: 680px) {{
      .edl-steps {{ grid-template-columns: 1fr; }}
    }}

    .edl-step {{
      padding: 10px 12px;
      border-radius: var(--radius-sm);
      background: var(--surface-2);
      border: 1px solid var(--border);
      font-size: 12.5px;
    }}

    .edl-step b {{
      display: block;
      margin-bottom: 3px;
      color: var(--text);
    }}
  </style>
</head>
<body>
  <div class="shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">Y7</div>
        <div>
          <h1>联想拯救者 Y700 四代 · 图形化安装向导</h1>
          <p>原生 macOS / 双系统 / 三系统 · 一步一步跟着点，无需手敲命令行</p>
        </div>
      </div>
      <div class="topbar-actions">
        <span id="pill-key" class="pill ok"><span class="dot"></span> 公开 AOSP 绿锁密钥已内置</span>
        <span id="pill-edl" class="pill warn"><span class="dot"></span> 9008 检测中…</span>
        <button type="button" class="btn sm" id="btn-open-mirror">网络加速 / 镜像</button>
        <button type="button" class="btn sm" id="btn-open-tools">工具箱 / 日志</button>
      </div>
    </header>

    <nav class="stepper" aria-label="安装步骤">
      <button type="button" class="step-chip active" data-step="1">
        <span class="step-num">1</span>
        <span><div class="step-title">选择模式</div><div class="step-sub">安装 / 更新 / 还原</div></span>
      </button>
      <button type="button" class="step-chip" data-step="2">
        <span class="step-num">2</span>
        <span><div class="step-title">环境与备份</div><div class="step-sub">自动体检 · 留存备份</div></span>
      </button>
      <button type="button" class="step-chip" data-step="3">
        <span class="step-num">3</span>
        <span><div class="step-title">系统与空间</div><div class="step-sub">选择组合 · 拖动调比例</div></span>
      </button>
      <button type="button" class="step-chip" data-step="4">
        <span class="step-num">4</span>
        <span><div class="step-title">确认并执行</div><div class="step-sub">安全干跑 · 实时进度</div></span>
      </button>
    </nav>

    <main class="panel">
      <!-- STEP 1: Choose Mode -->
      <section id="step-1">
        <div class="panel-head">
          <h2>第 1 步：你想给平板做什么？</h2>
          <p>第一次玩推荐选左上角第一张卡片，电脑只用 6 秒送进平板触控安装器，后面全在平板屏幕上点选完成。</p>
        </div>

        <div class="grid-2" id="mode-cards">
          <button type="button" class="choice-card selected" data-mode="tablet_installer">
            <span class="badge">新手首选 · Win / Mac / Linux 通用</span>
            <h3>首次安装 · 平板 3K 触控安装器（6 秒刷入）</h3>
            <p>最省心！不用自己提取原厂固件，也不用装 Linux 或 WSL2。刷入后平板直接亮起 3K 中文触控界面，自选单/双/三系统与空间比例，连 Wi-Fi 全自动装完。</p>
            <ul>
              <li>内置公开 AOSP 绿锁密钥，支持免解 BL</li>
              <li>只写 1 个引导分区，绝不触碰原厂底层保护区</li>
            </ul>
          </button>

          <button type="button" class="choice-card" data-mode="pc_install">
            <span class="badge info">Mac / Linux 电脑全量离线打包</span>
            <h3>首次安装 · 电脑端全量组装与直刷</h3>
            <p>适合希望在电脑上提前打包好全部系统（含自定义比例双系统 / 三系统 Mainline Linux）再一次刷入平板，或离线环境使用。</p>
            <ul>
              <li>可视化拖动滑块分配 Android / Linux / macOS 空间</li>
              <li>自动下载零固件预构建包并注入本机原厂固件</li>
            </ul>
          </button>

          <button type="button" class="choice-card" data-mode="update_macos">
            <span class="badge info">已装过 macOS 专用</span>
            <h3>无损更新 macOS（免 9008 · 约 1 分钟）</h3>
            <p>通过 Wi-Fi / 局域网把新版内核与驱动推送到平板，保留全部个人文件和软件，失败自动回退旧版。</p>
          </button>

          <button type="button" class="choice-card" data-mode="restore_android">
            <span class="badge warn">随时可退回</span>
            <h3>1 分钟还原原厂安卓</h3>
            <p>把之前备份的原厂引导和分区表完整写回平板，并逐字节校验，把全部存储空间还给安卓系统。</p>
          </button>
        </div>

        <div id="win-note" class="callout warn hidden" style="margin-top: 14px;">
          <strong>提示：当前电脑为 Windows</strong><br>
          推荐保持选择「平板 3K 触控安装器（6 秒刷入）」，无需 WSL2 即可直接完成全套安装！电脑端全量组装仅支持 Mac 或 Linux/WSL2。
        </div>

        <div class="footer-nav">
          <span class="hint" id="host-summary">正在读取本机环境…</span>
          <button type="button" class="btn primary" id="btn-next-1">下一步：检查环境与备份 →</button>
        </div>
      </section>

      <!-- STEP 2: Environment, 9008 & Backup -->
      <section id="step-2" class="hidden">
        <div class="panel-head">
          <h2>第 2 步：环境检测与原厂备份</h2>
          <p>公开 AOSP 绿锁密钥已直接内置在程序中，你只需要准备好高通引导文件和原厂备份（没有的话下面可以一键只读备份）。</p>
        </div>

        <div class="kv-grid">
          <div class="kv-card">
            <div class="k">本机环境</div>
            <div class="v" id="env-os">-</div>
          </div>
          <div class="kv-card">
            <div class="k">公开 AOSP 绿锁密钥</div>
            <div class="v" id="env-key" style="color: var(--ok);">已内置免下载</div>
          </div>
          <div class="kv-card">
            <div class="k">当前下载加速源</div>
            <div class="v" id="env-mirror">-</div>
          </div>
          <div class="kv-card">
            <div class="k">平板 9008 连接状态</div>
            <div class="v" id="env-edl">检测中…</div>
          </div>
        </div>

        <div id="env-missing-box" class="callout warn hidden"></div>

        <!-- 9008 guide & one-click backup (hidden only in update_macos) -->
        <div class="section" id="sec-firehose">
          <h3>
            <span>高通 9008 引导与原厂备份</span>
            <button type="button" class="btn sm" id="btn-refresh-edl">刷新 9008 检测</button>
          </h3>

          <div class="edl-steps">
            <div class="edl-step"><b>① 彻底关机</b>长按平板「电源 + 音量减」约 10 秒直到黑屏松手</div>
            <div class="edl-step"><b>② 按住音量加插线</b>只按住「音量加」不放，用数据线直连电脑原生 USB 口</div>
            <div class="edl-step"><b>③ 等待亮绿灯</b>保持 3～5 秒松手（黑屏正常），上方亮绿灯即已连上</div>
          </div>

          <div class="field">
            <label for="inp-firehose">Firehose 引导文件（prog_firehose_ddr.elf）</label>
            <div class="input-row">
              <input type="text" id="inp-firehose" placeholder="点击右侧按钮选择 prog_firehose_ddr.elf">
              <button type="button" class="btn" data-pick="inp-firehose" data-kind="file">选择文件</button>
            </div>
            <div class="hint">高通 9008 读写必备，如已在常见目录中会自动填入。</div>
          </div>

          <div class="field" style="display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:10px; padding-top:6px;">
            <div>
              <strong>还没备份过原厂引导和分区表？</strong>
              <div class="hint">只读操作，绝对不会修改平板任何数据；备份会保存在 <code>~/EldenMacOS-Work/backups/</code>。</div>
            </div>
            <div style="display:flex; gap:8px;">
              <button type="button" class="btn" id="btn-backup-dry">仅预演备份</button>
              <button type="button" class="btn primary" id="btn-backup-run">一键 9008 只读备份</button>
            </div>
          </div>
        </div>

        <!-- Backup file pickers -->
        <div class="section" id="sec-backups">
          <h3>
            <span>原厂备份文件（选好后自动识别容量与绿锁状态）</span>
            <button type="button" class="btn sm" id="btn-inspect-files">立即体检</button>
          </h3>

          <div class="field" id="fld-stock-boot">
            <label for="inp-stock-boot">原厂引导备份（boot_a.img / boot_b.img，约 96 MB）</label>
            <div class="input-row">
              <input type="text" id="inp-stock-boot" placeholder="点击右侧按钮选择 boot_a.img">
              <button type="button" class="btn" data-pick="inp-stock-boot" data-kind="file">选择文件</button>
            </div>
          </div>

          <div class="field" id="fld-gpt0">
            <label for="inp-gpt0">原厂分区表备份（gpt_main0.bin）</label>
            <div class="input-row">
              <input type="text" id="inp-gpt0" placeholder="点击右侧按钮选择 gpt_main0.bin">
              <button type="button" class="btn" data-pick="inp-gpt0" data-kind="file">选择文件</button>
            </div>
          </div>

          <div class="field hidden" id="fld-gpt0-bak">
            <label for="inp-gpt0-bak">原厂备份分区表（gpt_backup0.bin，可选，还原原厂建议选上）</label>
            <div class="input-row">
              <input type="text" id="inp-gpt0-bak" placeholder="可选：点击选择 gpt_backup0.bin">
              <button type="button" class="btn" data-pick="inp-gpt0-bak" data-kind="file">选择文件</button>
            </div>
          </div>

          <details style="margin-top: 8px;">
            <summary>高级选项：B 槽设备或已解锁 Bootloader</summary>
            <div style="margin-top: 10px;">
              <div class="field">
                <label for="sel-slot">当前安卓激活槽位（绝大多数机器默认 A 槽）</label>
                <select id="sel-slot">
                  <option value="a">A 槽（默认 boot_a）</option>
                  <option value="b">B 槽（boot_b，需额外提供 gpt_main4.bin）</option>
                </select>
              </div>
              <div class="field hidden" id="fld-gpt4">
                <label for="inp-gpt4">LUN4 分区表备份（gpt_main4.bin，仅 B 槽需要）</label>
                <div class="input-row">
                  <input type="text" id="inp-gpt4" placeholder="选择 gpt_main4.bin">
                  <button type="button" class="btn" data-pick="inp-gpt4" data-kind="file">选择文件</button>
                </div>
              </div>
              <label class="check-label">
                <input type="checkbox" id="chk-unlocked-bl">
                <span><span>我的平板已经解锁 Bootloader（跳过绿锁签名，走已解锁路线）</span></span>
              </label>
            </div>
          </details>

          <div id="inspect-result" class="callout ok hidden" style="margin-top: 12px;"></div>
        </div>

        <!-- Update-only inputs -->
        <div class="section hidden" id="sec-update-inputs">
          <h3>无损更新所需文件（与上次安装自动联动）</h3>
          <div class="field">
            <label for="inp-upd-fw">本机 10 个专有固件目录</label>
            <div class="input-row">
              <input type="text" id="inp-upd-fw" placeholder="选择包含固件的文件夹">
              <button type="button" class="btn" data-pick="inp-upd-fw" data-kind="dir">选择文件夹</button>
            </div>
          </div>
          <div class="field">
            <label for="inp-upd-disk">上次组装缓存的系统盘（disk.img）</label>
            <div class="input-row">
              <input type="text" id="inp-upd-disk" placeholder="选择 disk.img">
              <button type="button" class="btn" data-pick="inp-upd-disk" data-kind="file">选择文件</button>
            </div>
          </div>
          <div class="field">
            <label for="inp-upd-inv">系统清单元数据（root-inventory.json）</label>
            <div class="input-row">
              <input type="text" id="inp-upd-inv" placeholder="选择 root-inventory.json">
              <button type="button" class="btn" data-pick="inp-upd-inv" data-kind="file">选择文件</button>
            </div>
          </div>
        </div>

        <div class="footer-nav">
          <button type="button" class="btn" id="btn-prev-2">← 上一步</button>
          <button type="button" class="btn primary" id="btn-next-2">下一步：配置系统与比例 →</button>
        </div>
      </section>

      <!-- STEP 3: OS Selection, Custom Ratio Sliders & Options -->
      <section id="step-3" class="hidden">
        <div class="panel-head">
          <h2 id="step3-title">第 3 步：选择系统组合与空间比例</h2>
          <p id="step3-desc">拖动滑块自由分配每个系统的容量，彩色容量条会实时显示分配结果。</p>
        </div>

        <!-- Mode: tablet_installer info -->
        <div id="cfg-tablet" class="hidden">
          <div class="callout ok">
            <strong>最省心的体验：系统组合与空间比例将在平板 3K 触控屏上直接选！</strong><br>
            电脑端只需 6 秒把经过内置公开 AOSP 密钥签名的触控安装器送进平板。重启约 16 秒后，平板屏幕会直接出现中文触控向导：
            <ul style="margin:6px 0 0; padding-left:18px;">
              <li>自动只读提取本机全部原厂固件（Wi-Fi / GPU / 音频 / 传感器），无需手动折腾；</li>
              <li>屏幕点选「Android + macOS 双系统」「Android + Linux + macOS 三系统」或「纯单系统 macOS」；</li>
              <li>用屏幕上的 <code>-16G / +16G</code> 按钮自由调整比例，连上 Wi-Fi 一键装完！</li>
            </ul>
          </div>
          <div class="section">
            <h3>刷入前配置预览</h3>
            <div class="kv-grid">
              <div class="kv-card"><div class="k">安装器镜像</div><div class="v">elden-installer-gki-v4.img（自动下载并核对 SHA-256）</div></div>
              <div class="kv-card"><div class="k">绿锁签名密钥</div><div class="v" style="color:var(--ok);">内置公开 AOSP 测试密钥（免下载）</div></div>
              <div class="kv-card"><div class="k">写入范围</div><div class="v">仅写入 1 个引导分区（约 6 秒）</div></div>
            </div>
          </div>
        </div>

        <!-- Mode: pc_install config -->
        <div id="cfg-pc" class="hidden">
          <div class="grid-3" id="os-cards" style="margin-bottom: 14px;">
            <button type="button" class="choice-card selected" data-preset="android-macos">
              <span class="badge">最推荐</span>
              <h3>Android + macOS</h3>
              <p>保留原厂安卓，开机 3K 触控选单切换双系统。</p>
            </button>
            <button type="button" class="choice-card" data-preset="android-linux-macos">
              <span class="badge info">全能三系统</span>
              <h3>Android + Linux + macOS</h3>
              <p>一机三用，含自动注入本机固件的 Mainline Linux。</p>
            </button>
            <button type="button" class="choice-card" data-preset="macos-only">
              <span class="badge info">空间最大</span>
              <h3>纯单系统 macOS</h3>
              <p>全部空间留给 macOS，仍可随时 1 分钟还原安卓。</p>
            </button>
          </div>

          <div class="section" id="sec-sliders">
            <h3>
              <span>自定义空间分配比例</span>
              <span style="font-size:12.5px; font-weight:500; color:var(--muted);">
                机型存储：
                <select id="sel-sku" style="width:auto; padding:4px 8px; font-size:12.5px;">
                  <option value="256">256 GB（约 210 GiB 可用）</option>
                  <option value="512" selected>512 GB（约 448 GiB 可用）</option>
                  <option value="1024">1 TB（约 926 GiB 可用）</option>
                </select>
              </span>
            </h3>

            <div class="preset-pills">
              <button type="button" class="btn sm" data-ratio="balanced">均衡推荐</button>
              <button type="button" class="btn sm" data-ratio="macos_big">macOS 留大空间</button>
              <button type="button" class="btn sm" data-ratio="android_big">安卓留大空间</button>
            </div>

            <div class="storage-bar" id="storage-bar" aria-label="磁盘空间分配预览"></div>
            <div class="legend" id="storage-legend"></div>

            <div id="slider-android-wrap" class="slider-row">
              <label for="rng-android">Android 空间</label>
              <input type="range" id="rng-android" min="16" max="320" step="8" value="128">
              <strong id="val-android">128 GiB</strong>
            </div>

            <div id="slider-linux-wrap" class="slider-row hidden">
              <label for="rng-linux">Linux 空间</label>
              <input type="range" id="rng-linux" min="32" max="256" step="8" value="96">
              <strong id="val-linux">96 GiB</strong>
            </div>

            <div id="slider-shared-wrap" class="slider-row">
              <label for="rng-shared">跨系统共享盘 (可选)</label>
              <input type="range" id="rng-shared" min="0" max="128" step="8" value="0">
              <strong id="val-shared">不划分</strong>
            </div>

            <label class="check-label hidden" id="lbl-linux-rootfs">
              <input type="checkbox" id="chk-linux-rootfs" checked>
              <span><span>自动下载零固件 Linux 7.3.6 预构建包并注入本机固件，打包直刷镜像（推荐，开机直接进 Linux）</span></span>
            </label>
          </div>

          <div class="section">
            <h3>本机固件与 macOS 账户设置</h3>
            <div class="field">
              <label for="inp-fw-dir">本机提取的 10 个专有固件目录（必填）</label>
              <div class="input-row">
                <input type="text" id="inp-fw-dir" placeholder="点击右侧按钮选择固件目录">
                <button type="button" class="btn" data-pick="inp-fw-dir" data-kind="dir">选择文件夹</button>
              </div>
            </div>
            <div class="field">
              <label for="inp-sensors">传感器校准包 erhai-sensors.pack（可选，用于自动旋屏与自动亮度）</label>
              <div class="input-row">
                <input type="text" id="inp-sensors" placeholder="留空将自动从固件目录寻找">
                <button type="button" class="btn" data-pick="inp-sensors" data-kind="file">选择文件</button>
              </div>
            </div>
            <div class="grid-3">
              <div class="field">
                <label for="sel-ram">平板内存规格</label>
                <select id="sel-ram">
                  <option value="16" selected>16 GB 内存（默认）</option>
                  <option value="12">12 GB 内存（自动降 GPU 预留）</option>
                </select>
              </div>
              <div class="field">
                <label for="inp-mac-user">macOS 用户名（英文小写）</label>
                <input type="text" id="inp-mac-user" value="y700">
              </div>
              <div class="field">
                <label for="inp-mac-pass">macOS 开机密码</label>
                <input type="text" id="inp-mac-pass" value="123456">
              </div>
            </div>
          </div>
        </div>

        <!-- Mode: update_macos config -->
        <div id="cfg-update" class="hidden">
          <div class="section">
            <h3>选择推送方式</h3>
            <div class="field">
              <label for="sel-ota-channel">传输通道</label>
              <select id="sel-ota-channel">
                <option value="ssh" selected>Wi-Fi / 局域网 SSH 机内原子更新（推荐，免插线）</option>
                <option value="dbg3">USB 调试串口（DBG3）机内更新</option>
                <option value="local_only">仅在电脑本地生成新版 BOOT.BIN，暂不推送</option>
              </select>
            </div>
            <div class="field" id="fld-ssh-host">
              <label for="inp-ssh-host">平板 SSH 地址</label>
              <input type="text" id="inp-ssh-host" value="erhai@Lenovo-Legion-Y700-Gen-4.local">
            </div>
            <label class="check-label">
              <input type="checkbox" id="chk-ota-reboot" checked>
              <span><span>校验通过后自动重启平板生效（旧版自动保留，启动异常会自动回滚）</span></span>
            </label>
          </div>
        </div>

        <!-- Mode: restore_android config -->
        <div id="cfg-restore" class="hidden">
          <div class="section">
            <h3>还原范围确认</h3>
            <label class="check-label">
              <input type="checkbox" id="chk-restore-gpt" checked>
              <span><span>同时恢复原厂分区表，把全部存储空间完整还给安卓系统（推荐）</span></span>
            </label>
            <div class="callout ok" style="margin-top: 10px; margin-bottom: 0;">
              <strong>逐字节回读校验</strong><br>
              写回原厂引导与分区表后，向导会自动从平板回读并比对 SHA-256，确认一字不差。
            </div>
          </div>
        </div>

        <div class="footer-nav">
          <button type="button" class="btn" id="btn-prev-3">← 上一步</button>
          <button type="button" class="btn primary" id="btn-next-3">下一步：核对清单并执行 →</button>
        </div>
      </section>

      <!-- STEP 4: Review, Safety Confirm & Live Execution -->
      <section id="step-4" class="hidden">
        <div class="panel-head">
          <h2>第 4 步：核对清单并开始执行</h2>
          <p>可以先点「仅预演试跑」确认流程无误，再点「开始正式执行」。所有写机操作前都会自动通过安全门禁与模拟校验。</p>
        </div>

        <div id="review-box" class="section">
          <h3>即将执行的内容摘要</h3>
          <div id="review-kv" class="kv-grid"></div>
          <div class="callout ok" style="margin-bottom: 0;">
            <strong>安全红线保护已开启</strong><br>
            原厂底层保护分区（基带 / 指纹 / 校准数据）全程锁定只读保护；真实写入前会自动运行模拟干跑（<code>qdl -n</code>）与完整性体检。
          </div>
        </div>

        <div style="display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin-bottom:14px;">
          <button type="button" class="btn" id="btn-run-dry">先模拟试跑（不写入平板）</button>
          <button type="button" class="btn primary" id="btn-run-real">开始正式执行</button>
          <button type="button" class="btn danger hidden" id="btn-cancel-job">中止当前任务</button>
          <button type="button" class="btn hidden" id="btn-open-out">打开输出目录</button>
        </div>

        <div id="job-panel" class="section hidden">
          <h3>
            <span id="job-step-label">准备中…</span>
            <span id="job-percent" style="font-size:13px; color:var(--muted);">0%</span>
          </h3>
          <progress id="job-progress" max="100" value="0"></progress>
          <div id="job-banner" class="callout hidden" style="margin-top:12px; margin-bottom:0;"></div>
          <details id="log-details" open style="margin-top:10px;">
            <summary>查看实时执行日志</summary>
            <pre class="logbox" id="job-log"></pre>
          </details>
        </div>

        <div class="footer-nav">
          <button type="button" class="btn" id="btn-prev-4">← 返回修改配置</button>
          <button type="button" class="btn" id="btn-restart">回到首页</button>
        </div>
      </section>
    </main>
  </div>

  <!-- Native Modal Dialog: Safety Confirmation before real flashing -->
  <dialog id="dlg-confirm" aria-labelledby="dlg-confirm-title">
    <h3 id="dlg-confirm-title">开始写入平板前，请最后确认 3 件事</h3>
    <p style="margin:0 0 12px; font-size:13.5px; color:var(--muted);">确认以下安全条件后，再点击「确认开始」：</p>
    <label class="check-label">
      <input type="checkbox" class="confirm-chk">
      <span><span>平板电量 ≥ 50%，数据线直连电脑主板原生 USB 口（不要经过扩展坞）</span></span>
    </label>
    <label class="check-label">
      <input type="checkbox" class="confirm-chk">
      <span><span>我已妥善留存原厂备份，写入过程中不会拔线或强制重启</span></span>
    </label>
    <label class="check-label">
      <input type="checkbox" class="confirm-chk">
      <span><span>我已知晓将执行本次安装/更新/还原操作</span></span>
    </label>
    <div class="dialog-actions">
      <button type="button" class="btn" id="btn-dlg-cancel" autofocus>先取消</button>
      <button type="button" class="btn primary" id="btn-dlg-ok" disabled>确认开始执行</button>
    </div>
  </dialog>

  <!-- Native Modal Dialog: Mirror & Speed Test -->
  <dialog id="dlg-mirror" aria-labelledby="dlg-mirror-title">
    <h3 id="dlg-mirror-title">网络下载加速与镜像设置</h3>
    <p style="margin:0 0 12px; font-size:13px; color:var(--muted);">
      无论选择哪条下载线路，程序都会强制核对 SHA-256 校验值与公开密钥指纹，镜像源无法篡改文件。
    </p>
    <div class="field">
      <label for="sel-mirror-mode">选择下载方式</label>
      <select id="sel-mirror-mode"></select>
    </div>
    <div class="field hidden" id="fld-mirror-custom">
      <label for="inp-mirror-custom">自定义 GitHub 加速前缀</label>
      <input type="text" id="inp-mirror-custom" placeholder="例如 https://gh-proxy.org/">
    </div>
    <div class="field hidden" id="fld-mirror-proxy">
      <label for="inp-mirror-proxy">本地代理地址</label>
      <input type="text" id="inp-mirror-proxy" placeholder="例如 http://127.0.0.1:7890">
    </div>
    <div style="display:flex; gap:8px; margin:10px 0;">
      <button type="button" class="btn" id="btn-probe-mirrors">一键测速并选最快源</button>
      <span id="probe-status" style="font-size:12.5px; color:var(--muted); align-self:center;"></span>
    </div>
    <div id="probe-results" style="font-size:12.5px;"></div>
    <div class="dialog-actions">
      <button type="button" class="btn" id="btn-mirror-close" autofocus>关闭</button>
      <button type="button" class="btn primary" id="btn-mirror-save">保存设置</button>
    </div>
  </dialog>

  <!-- Native Modal Dialog: Toolbox (Companion Toolkit & Blackbox Logs) -->
  <dialog id="dlg-tools" aria-labelledby="dlg-tools-title">
    <h3 id="dlg-tools-title">配套小工具与排错日志</h3>
    <p style="margin:0 0 12px; font-size:13px; color:var(--muted);">
      装好 macOS 之后，可在此通过局域网一键安装菜单栏工具（EldenStatus 一键切换系统）或拉取排错黑匣子日志。
    </p>
    <div class="field">
      <label for="inp-tool-ssh">平板 SSH 地址</label>
      <input type="text" id="inp-tool-ssh" value="erhai@Lenovo-Legion-Y700-Gen-4.local">
    </div>
    <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:10px;">
      <button type="button" class="btn primary" id="btn-tool-toolkit">同步配套工具到平板</button>
      <button type="button" class="btn" id="btn-tool-blackbox">一键拉取黑匣子排错日志</button>
    </div>
    <div class="dialog-actions">
      <button type="button" class="btn" id="btn-tools-close" autofocus>关闭</button>
    </div>
  </dialog>

  <script>
    const TOKEN = {token_json};
    const RELEASE_TAG = {tag_json};

    const app = {{
      step: 1,
      mode: 'tablet_installer',
      preset: 'android-macos',
      skuGb: 512,
      env: null,
      state: null,
      mirrors: {{}},
      edl: {{ connected: false, details: '' }},
      inspectData: null,
      activeJobId: null,
      jobNextIdx: 0,
      jobPollTimer: null,
      lastOutDir: '',
      pendingAction: null,
    }};

    const $ = (id) => document.getElementById(id);

    async function apiGet(url) {{
      const resp = await fetch(url, {{ cache: 'no-store' }});
      if (!resp.ok) throw new Error(await resp.text());
      return resp.json();
    }}

    async function apiPost(url, payload) {{
      const resp = await fetch(url, {{
        method: 'POST',
        headers: {{
          'Content-Type': 'application/json',
          'X-Elden-Token': TOKEN,
        }},
        body: JSON.stringify(payload || {{}}),
      }});
      const data = await resp.json().catch(() => ({{ error: resp.statusText }}));
      if (!resp.ok) throw new Error(data.error || resp.statusText);
      return data;
    }}

    function goStep(n) {{
      app.step = n;
      for (let i = 1; i <= 4; i++) {{
        $(`step-${{i}}`).classList.toggle('hidden', i !== n);
        const chip = document.querySelector(`.step-chip[data-step="${{i}}"]`);
        chip.classList.toggle('active', i === n);
        chip.classList.toggle('done', i < n);
      }}
      if (n === 2) refreshStep2Visibility();
      if (n === 3) refreshStep3Visibility();
      if (n === 4) renderReview();
      window.scrollTo({{ top: 0, behavior: 'smooth' }});
    }}

    function refreshStep2Visibility() {{
      const isUpd = app.mode === 'update_macos';
      const isRes = app.mode === 'restore_android';
      $('sec-firehose').classList.toggle('hidden', isUpd);
      $('sec-backups').classList.toggle('hidden', isUpd);
      $('sec-update-inputs').classList.toggle('hidden', !isUpd);
      $('fld-gpt0').classList.toggle('hidden', app.mode === 'tablet_installer');
      $('fld-gpt0-bak').classList.toggle('hidden', !isRes);
      $('fld-gpt4').classList.toggle('hidden', $('sel-slot').value !== 'b');
    }}

    function refreshStep3Visibility() {{
      $('cfg-tablet').classList.toggle('hidden', app.mode !== 'tablet_installer');
      $('cfg-pc').classList.toggle('hidden', app.mode !== 'pc_install');
      $('cfg-update').classList.toggle('hidden', app.mode !== 'update_macos');
      $('cfg-restore').classList.toggle('hidden', app.mode !== 'restore_android');

      const titles = {{
        tablet_installer: ['第 3 步：确认平板触控安装器配置', '系统组合与空间比例会在平板 3K 屏幕上直观触控选择，这里只需确认签名信息。'],
        pc_install: ['第 3 步：选择系统组合与拖动滑块调比例', '自由调整 Android / Linux / 共享盘与 macOS 容量，彩色容量条实时预览。'],
        update_macos: ['第 3 步：选择无损推送方式', '推荐使用局域网 SSH 免插线更新，旧版会自动保留可回滚。'],
        restore_android: ['第 3 步：确认还原原厂范围', '恢复引导与分区表后会自动逐字节校验，确保完好无损。'],
      }};
      $('step3-title').textContent = titles[app.mode][0];
      $('step3-desc').textContent = titles[app.mode][1];

      if (app.mode === 'pc_install') {{
        refreshPresetSliders();
      }}
    }}

    async function refreshPresetSliders() {{
      const isSingle = app.preset === 'macos-only';
      const hasLinux = app.preset === 'android-linux-macos';
      $('sec-sliders').classList.toggle('hidden', isSingle);
      $('slider-linux-wrap').classList.toggle('hidden', !hasLinux);
      $('lbl-linux-rootfs').classList.toggle('hidden', !hasLinux);
      if (!isSingle) {{
        await updateLayoutPreview();
      }}
    }}

    async function updateLayoutPreview() {{
      const sku = parseInt($('sel-sku').value, 10) || 512;
      const andGib = parseInt($('rng-android').value, 10) || 128;
      const linGib = app.preset === 'android-linux-macos' ? (parseInt($('rng-linux').value, 10) || 96) : 0;
      const shGib = parseInt($('rng-shared').value, 10) || 0;
      const preview = await apiPost('/api/layout-preview', {{
        sku_gb: sku,
        preset: app.preset,
        android_gib: andGib,
        linux_gib: linGib,
        shared_gib: shGib,
      }});
      $('rng-android').max = preview.limits.android_max;
      $('rng-android').value = preview.android_gib;
      $('val-android').textContent = `${{preview.android_gib}} GiB (${{preview.pct.android}}%)`;

      if (app.preset === 'android-linux-macos') {{
        $('rng-linux').max = preview.limits.linux_max;
        $('rng-linux').value = preview.linux_gib;
        $('val-linux').textContent = `${{preview.linux_gib}} GiB (${{preview.pct.linux}}%)`;
      }}

      $('rng-shared').max = preview.limits.shared_max;
      $('rng-shared').value = preview.shared_gib;
      $('val-shared').textContent = preview.shared_gib > 0 ? `${{preview.shared_gib}} GiB (${{preview.pct.shared}}%)` : '不划分';

      const segs = [];
      const legs = [];
      const addSeg = (cls, label, gib, pct, color) => {{
        if (gib <= 0) return;
        segs.push(`<div class="storage-seg ${{cls}}" style="width:${{Math.max(pct, 4)}}%">${{pct >= 11 ? `${{label}} ${{gib}}G` : ''}}</div>`);
        legs.push(`<span class="legend-item"><span class="swatch" style="background:${{color}}"></span>${{label}}：<b>${{gib}} GiB</b> (${{pct}}%)</span>`);
      }};
      addSeg('seg-android', 'Android', preview.android_gib, preview.pct.android, 'var(--seg-android)');
      addSeg('seg-linux', 'Linux', preview.linux_gib, preview.pct.linux, 'var(--seg-linux)');
      addSeg('seg-shared', '共享盘', preview.shared_gib, preview.pct.shared, 'var(--seg-shared)');
      addSeg('seg-macos', 'macOS', preview.macos_gib, preview.pct.macos, 'var(--seg-macos)');
      $('storage-bar').innerHTML = segs.join('');
      $('storage-legend').innerHTML = legs.join('');
    }}

    function applyRatioPreset(kind) {{
      const sku = parseInt($('sel-sku').value, 10) || 512;
      const usable = sku >= 900 ? 926 : (sku >= 512 ? 448 : 210);
      const hasLinux = app.preset === 'android-linux-macos';
      if (kind === 'balanced') {{
        $('rng-android').value = Math.round((usable * (hasLinux ? 0.28 : 0.32)) / 8) * 8;
        if (hasLinux) $('rng-linux').value = Math.round((usable * 0.22) / 8) * 8;
      }} else if (kind === 'macos_big') {{
        $('rng-android').value = Math.max(32, Math.round((usable * 0.16) / 8) * 8);
        if (hasLinux) $('rng-linux').value = Math.max(48, Math.round((usable * 0.14) / 8) * 8);
      }} else if (kind === 'android_big') {{
        $('rng-android').value = Math.round((usable * (hasLinux ? 0.45 : 0.56)) / 8) * 8;
        if (hasLinux) $('rng-linux').value = Math.max(48, Math.round((usable * 0.16) / 8) * 8);
      }}
      updateLayoutPreview();
    }}

    function collectConfig() {{
      return {{
        mode: app.mode,
        slot: $('sel-slot').value,
        unlocked_bl: $('chk-unlocked-bl').checked,
        firehose_path: $('inp-firehose').value.trim(),
        stock_boot: $('inp-stock-boot').value.trim(),
        gpt_main0: $('inp-gpt0').value.trim(),
        gpt_backup0: $('inp-gpt0-bak').value.trim(),
        gpt_main4: $('inp-gpt4').value.trim(),
        preset: app.preset,
        sku_gb: parseInt($('sel-sku').value, 10) || 512,
        android_gib: parseInt($('rng-android').value, 10) || 128,
        linux_gib: app.preset === 'android-linux-macos' ? (parseInt($('rng-linux').value, 10) || 96) : 0,
        shared_gib: parseInt($('rng-shared').value, 10) || 0,
        include_linux_rootfs: $('chk-linux-rootfs').checked,
        fw_dir: (app.mode === 'update_macos' ? $('inp-upd-fw').value : $('inp-fw-dir').value).trim(),
        sensors_pack: $('inp-sensors').value.trim(),
        ram_gb: $('sel-ram').value,
        mac_user: $('inp-mac-user').value.trim() || 'y700',
        mac_pass: $('inp-mac-pass').value.trim() || '123456',
        disk_img: $('inp-upd-disk').value.trim(),
        root_inventory: $('inp-upd-inv').value.trim(),
        ota_channel: $('sel-ota-channel').value,
        ssh_host: $('inp-ssh-host').value.trim() || 'erhai@Lenovo-Legion-Y700-Gen-4.local',
        ota_reboot: $('chk-ota-reboot').checked,
        restore_gpt: $('chk-restore-gpt').checked,
      }};
    }}

    function renderReview() {{
      const cfg = collectConfig();
      const modeNames = {{
        tablet_installer: '平板 3K 触控安装器（6 秒刷入）',
        pc_install: '电脑端全量组装与直刷',
        update_macos: '无损更新 macOS（免 9008）',
        restore_android: '1 分钟还原原厂安卓',
      }};
      const items = [
        ['执行模式', modeNames[cfg.mode] || cfg.mode],
        ['绿锁签名密钥', cfg.unlocked_bl ? '已解锁 Bootloader 模式' : '内置公开 AOSP 密钥（免下载）'],
      ];
      if (cfg.mode !== 'update_macos') {{
        items.push(['目标槽位', cfg.slot.toUpperCase() + ' 槽']);
        items.push(['原厂引导备份', cfg.stock_boot || '（未填写，请返回第 2 步选择或一键备份）']);
      }}
      if (cfg.mode === 'pc_install') {{
        const pMap = {{ 'android-macos': 'Android + macOS 双系统', 'android-linux-macos': 'Android + Linux + macOS 三系统', 'macos-only': '纯单系统 macOS' }};
        items.push(['系统组合', pMap[cfg.preset] || cfg.preset]);
        if (cfg.preset !== 'macos-only') {{
          const extra = cfg.preset === 'android-linux-macos' ? ` / Linux ${{cfg.linux_gib}}G` : '';
          const sh = cfg.shared_gib > 0 ? ` / 共享 ${{cfg.shared_gib}}G` : '';
          items.push(['自定义空间', `Android ${{cfg.android_gib}}G${{extra}}${{sh}} / 其余给 macOS`]);
        }}
        items.push(['固件目录', cfg.fw_dir || '（未填写，请返回第 3 步选择）']);
      }} else if (cfg.mode === 'update_macos') {{
        items.push(['推送通道', cfg.ota_channel === 'ssh' ? `局域网 SSH (${{cfg.ssh_host}})` : cfg.ota_channel]);
      }} else if (cfg.mode === 'restore_android') {{
        items.push(['恢复分区表', cfg.restore_gpt ? '是（回收全部空间给安卓）' : '否（仅还原引导）']);
      }}
      $('review-kv').innerHTML = items.map(([k, v]) => `<div class="kv-card"><div class="k">${{k}}</div><div class="v">${{escapeHtml(v)}}</div></div>`).join('');
    }}

    function escapeHtml(s) {{
      return String(s).replace(/[&<>"']/g, (c) => ({{ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }}[c]));
    }}

    async function refreshEdl() {{
      try {{
        const edl = await apiGet('/api/edl');
        app.edl = edl;
        const pill = $('pill-edl');
        pill.className = 'pill ' + (edl.connected ? 'ok' : 'warn');
        pill.innerHTML = `<span class="dot"></span> ${{edl.connected ? '已连上 9008 设备' : '未检测到 9008 设备'}}`;
        $('env-edl').textContent = edl.connected ? `已连接（${{edl.details || '05c6:9008'}}）` : '未连接（进入 9008 后自动识别）';
        $('env-edl').style.color = edl.connected ? 'var(--ok)' : 'var(--muted)';
      }} catch (_e) {{}}
    }}

    async function inspectSelectedFiles() {{
      const box = $('inspect-result');
      box.classList.remove('hidden', 'ok', 'warn', 'danger');
      box.classList.add('ok');
      box.textContent = '正在体检备份文件…';
      try {{
        const res = await apiPost('/api/inspect', {{
          gpt_main0: $('inp-gpt0').value.trim(),
          stock_boot: $('inp-stock-boot').value.trim(),
          fw_dir: $('inp-fw-dir').value.trim(),
        }});
        app.inspectData = res;
        const lines = [];
        let hasWarn = false;
        if (res.gpt) {{
          if (res.gpt.ok) {{
            app.skuGb = res.gpt.sku_gb;
            $('sel-sku').value = String(res.gpt.sku_gb);
            lines.push(`存储体检通过：${{res.gpt.sku_gb}} GB 机型（可用 ${{res.gpt.usable_gib}} GiB，底层保护分区完好）`);
          }} else {{
            hasWarn = true;
            lines.push(`分区表异常：${{res.gpt.error}}`);
          }}
        }}
        if (res.boot) {{
          if (res.boot.ok) {{
            lines.push(`引导体检：${{res.boot.route.summary}}`);
            if (res.boot.route.needs_oem_resign) hasWarn = true;
          }} else {{
            hasWarn = true;
            lines.push(`引导文件异常：${{res.boot.error}}`);
          }}
        }}
        if (res.fw) {{
          if (res.fw.ok) {{
            lines.push(`固件体检通过：10 个专有固件核验完好${{res.fw.sensors_pack ? '（已自动发现传感器包）' : ''}}`);
            if (res.fw.sensors_pack && !$('inp-sensors').value.trim()) {{
              $('inp-sensors').value = res.fw.sensors_pack;
            }}
          }} else {{
            hasWarn = true;
            lines.push(`固件目录待补充：${{res.fw.error}}`);
          }}
        }}
        if (!lines.length) {{
          lines.push('请先选择至少一个备份文件后再体检。');
        }}
        box.className = 'callout ' + (hasWarn ? 'warn' : 'ok');
        box.innerHTML = lines.map((l) => `<div>• ${{escapeHtml(l)}}</div>`).join('');
      }} catch (err) {{
        box.className = 'callout danger';
        box.textContent = '体检失败：' + err.message;
      }}
    }}

    async function startJob(action, extraPayload) {{
      const cfg = Object.assign(collectConfig(), extraPayload || {{}});
      $('job-panel').classList.remove('hidden');
      $('job-log').textContent = '';
      $('job-banner').classList.add('hidden');
      $('btn-open-out').classList.add('hidden');
      $('btn-run-dry').disabled = true;
      $('btn-run-real').disabled = true;
      $('btn-cancel-job').classList.remove('hidden');
      $('job-step-label').textContent = '正在启动任务…';
      $('job-progress').value = 5;
      $('job-percent').textContent = '5%';

      try {{
        const res = await apiPost('/api/job/start', {{ action, config: cfg }});
        app.activeJobId = res.job_id;
        app.jobNextIdx = 0;
        if (app.jobPollTimer) clearInterval(app.jobPollTimer);
        app.jobPollTimer = setInterval(pollJob, 450);
        pollJob();
      }} catch (err) {{
        $('btn-run-dry').disabled = false;
        $('btn-run-real').disabled = false;
        $('btn-cancel-job').classList.add('hidden');
        $('job-banner').className = 'callout danger';
        $('job-banner').classList.remove('hidden');
        $('job-banner').textContent = '无法启动任务：' + err.message;
      }}
    }}

    async function pollJob() {{
      if (!app.activeJobId) return;
      try {{
        const data = await apiGet(`/api/job/status?id=${{encodeURIComponent(app.activeJobId)}}&since=${{app.jobNextIdx}}`);
        if (data.lines && data.lines.length) {{
          const box = $('job-log');
          box.textContent += data.lines.join('\\n') + '\\n';
          box.scrollTop = box.scrollHeight;
          app.jobNextIdx = data.next_idx;
        }}
        $('job-step-label').textContent = data.step_label || '执行中…';
        $('job-progress').value = data.percent || 0;
        $('job-percent').textContent = `${{data.percent || 0}}%`;

        if (data.status !== 'running') {{
          clearInterval(app.jobPollTimer);
          app.jobPollTimer = null;
          $('btn-run-dry').disabled = false;
          $('btn-run-real').disabled = false;
          $('btn-cancel-job').classList.add('hidden');

          const banner = $('job-banner');
          banner.classList.remove('hidden', 'ok', 'warn', 'danger');
          if (data.status === 'done') {{
            banner.classList.add('ok');
            banner.innerHTML = `<strong>执行完成！</strong><br>${{escapeHtml(data.summary || '全部步骤已通过校验。')}}`;
            if (data.out_dir) {{
              app.lastOutDir = data.out_dir;
              $('btn-open-out').classList.remove('hidden');
            }}
            // Refresh state in case backup populated paths
            await reloadBootstrapQuiet();
          }} else if (data.status === 'cancelled') {{
            banner.classList.add('warn');
            banner.textContent = '任务已手动中止。已生成的中间文件会安全保留。';
          }} else {{
            banner.classList.add('danger');
            banner.innerHTML = `<strong>执行未完成</strong><br>${{escapeHtml(data.error || '请展开下方日志查看具体原因。')}}`;
          }}
        }}
      }} catch (_e) {{}}
    }}

    function openConfirmDialog(action) {{
      app.pendingAction = action;
      const checks = document.querySelectorAll('.confirm-chk');
      checks.forEach((c) => {{ c.checked = false; }});
      $('btn-dlg-ok').disabled = true;
      $('dlg-confirm').showModal();
    }}

    async function reloadBootstrapQuiet() {{
      const data = await apiGet('/api/bootstrap');
      app.env = data.env;
      app.state = data.state;
      app.mirrors = data.mirrors;
      hydrateFromBootstrap(data);
    }}

    function hydrateFromBootstrap(data) {{
      const env = data.env;
      const st = data.state;
      $('host-summary').textContent = `当前电脑：${{env.os}} (${{env.arch}}) · 预构建版本 ${{data.release_tag}}`;
      $('env-os').textContent = `${{env.os}} (${{env.arch}})${{env.is_wsl ? ' [WSL2]' : ''}}`;
      $('env-mirror').textContent = data.mirror_label;

      const keyPill = $('pill-key');
      if (data.bundled_key && data.bundled_key.sha1_ok) {{
        keyPill.className = 'pill ok';
        keyPill.innerHTML = '<span class="dot"></span> 公开 AOSP 绿锁密钥已内置';
        $('env-key').textContent = `已内置（SHA-1 ${{data.bundled_key.sha1_prefix}}…）`;
        $('env-key').style.color = 'var(--ok)';
      }} else {{
        keyPill.className = 'pill warn';
        keyPill.innerHTML = '<span class="dot"></span> 密钥将自动获取';
        $('env-key').textContent = '未找到内置文件（执行时自动获取并验签）';
        $('env-key').style.color = 'var(--warn)';
      }}

      $('win-note').classList.toggle('hidden', env.supported_host);

      const missing = [].concat(env.missing_flash || [], env.missing_pack || []);
      const mBox = $('env-missing-box');
      if (missing.length) {{
        mBox.classList.remove('hidden');
        mBox.innerHTML = `<strong>检测到本机缺少工具：${{escapeHtml(missing.join(', '))}}</strong><br>建议安装命令：<code>${{escapeHtml(env.install_hint)}}</code>`;
      }} else {{
        mBox.classList.add('hidden');
      }}

      if (st.firehose_path && !$('inp-firehose').value) $('inp-firehose').value = st.firehose_path;
      if (st.stock_boot && !$('inp-stock-boot').value) $('inp-stock-boot').value = st.stock_boot;
      if (st.gpt_main0 && !$('inp-gpt0').value) $('inp-gpt0').value = st.gpt_main0;
      if (st.gpt_backup0 && !$('inp-gpt0-bak').value) $('inp-gpt0-bak').value = st.gpt_backup0;
      if (st.gpt_main4 && !$('inp-gpt4').value) $('inp-gpt4').value = st.gpt_main4;
      if (st.fw_dir) {{
        if (!$('inp-fw-dir').value) $('inp-fw-dir').value = st.fw_dir;
        if (!$('inp-upd-fw').value) $('inp-upd-fw').value = st.fw_dir;
      }}
      if (st.sensors_pack && !$('inp-sensors').value) $('inp-sensors').value = st.sensors_pack;
      if (st.disk_img && !$('inp-upd-disk').value) $('inp-upd-disk').value = st.disk_img;
      if (st.root_inventory && !$('inp-upd-inv').value) $('inp-upd-inv').value = st.root_inventory;
      if (st.tablet_ssh_host) {{
        $('inp-ssh-host').value = st.tablet_ssh_host;
        $('inp-tool-ssh').value = st.tablet_ssh_host;
      }}
      $('sel-slot').value = st.slot || 'a';
      $('chk-unlocked-bl').checked = Boolean(st.unlocked_bl);

      // Populate mirror modal
      const selM = $('sel-mirror-mode');
      selM.innerHTML = Object.entries(data.mirrors).map(([k, v]) =>
        `<option value="${{k}}" ${{k === st.mirror_mode ? 'selected' : ''}}>${{escapeHtml(v.label)}}</option>`
      ).join('');
      $('inp-mirror-custom').value = st.custom_mirror_prefix || '';
      $('inp-mirror-proxy').value = st.proxy_url || '';
      toggleMirrorFields();
    }}

    function toggleMirrorFields() {{
      const v = $('sel-mirror-mode').value;
      $('fld-mirror-custom').classList.toggle('hidden', v !== 'custom');
      $('fld-mirror-proxy').classList.toggle('hidden', v !== 'proxy');
    }}

    // Wire events
    document.querySelectorAll('.step-chip').forEach((btn) => {{
      btn.addEventListener('click', () => goStep(parseInt(btn.dataset.step, 10)));
    }});

    document.querySelectorAll('#mode-cards .choice-card').forEach((card) => {{
      card.addEventListener('click', () => {{
        document.querySelectorAll('#mode-cards .choice-card').forEach((c) => c.classList.remove('selected'));
        card.classList.add('selected');
        app.mode = card.dataset.mode;
      }});
    }});

    document.querySelectorAll('#os-cards .choice-card').forEach((card) => {{
      card.addEventListener('click', () => {{
        document.querySelectorAll('#os-cards .choice-card').forEach((c) => c.classList.remove('selected'));
        card.classList.add('selected');
        app.preset = card.dataset.preset;
        refreshPresetSliders();
      }});
    }});

    document.querySelectorAll('[data-ratio]').forEach((btn) => {{
      btn.addEventListener('click', () => applyRatioPreset(btn.dataset.ratio));
    }});

    ['rng-android', 'rng-linux', 'rng-shared', 'sel-sku'].forEach((id) => {{
      $(id).addEventListener('input', () => updateLayoutPreview());
      $(id).addEventListener('change', () => updateLayoutPreview());
    }});

    $('sel-slot').addEventListener('change', refreshStep2Visibility);
    $('sel-ota-channel').addEventListener('change', () => {{
      $('fld-ssh-host').classList.toggle('hidden', $('sel-ota-channel').value !== 'ssh');
    }});

    $('btn-next-1').addEventListener('click', () => goStep(2));
    $('btn-prev-2').addEventListener('click', () => goStep(1));
    $('btn-next-2').addEventListener('click', () => goStep(3));
    $('btn-prev-3').addEventListener('click', () => goStep(2));
    $('btn-next-3').addEventListener('click', () => goStep(4));
    $('btn-prev-4').addEventListener('click', () => goStep(3));
    $('btn-restart').addEventListener('click', () => goStep(1));

    $('btn-refresh-edl').addEventListener('click', refreshEdl);
    $('btn-inspect-files').addEventListener('click', inspectSelectedFiles);

    // Native file/folder pickers
    document.querySelectorAll('[data-pick]').forEach((btn) => {{
      btn.addEventListener('click', async () => {{
        const targetId = btn.dataset.pick;
        const kind = btn.dataset.kind;
        btn.disabled = true;
        try {{
          const res = await apiPost('/api/pick-path', {{ kind }});
          if (res.path) {{
            $(targetId).value = res.path;
            if (['inp-gpt0', 'inp-stock-boot', 'inp-fw-dir'].includes(targetId)) {{
              inspectSelectedFiles();
            }}
          }} else if (res.unsupported) {{
            alert('当前系统未检测到图形文件弹窗，请直接把文件拖入或粘贴路径到输入框中。');
          }}
        }} catch (err) {{
          alert('选择路径失败：' + err.message);
        }} finally {{
          btn.disabled = false;
        }}
      }});
    }});

    $('btn-backup-dry').addEventListener('click', () => {{
      goStep(4);
      startJob('backup_9008', {{ dry_run: true }});
    }});
    $('btn-backup-run').addEventListener('click', () => {{
      goStep(4);
      startJob('backup_9008', {{ dry_run: false }});
    }});

    $('btn-run-dry').addEventListener('click', () => startJob(app.mode, {{ dry_run: true }}));
    $('btn-run-real').addEventListener('click', () => openConfirmDialog(app.mode));

    document.querySelectorAll('.confirm-chk').forEach((chk) => {{
      chk.addEventListener('change', () => {{
        const allOk = Array.from(document.querySelectorAll('.confirm-chk')).every((c) => c.checked);
        $('btn-dlg-ok').disabled = !allOk;
      }});
    }});

    $('btn-dlg-cancel').addEventListener('click', () => $('dlg-confirm').close());
    $('btn-dlg-ok').addEventListener('click', () => {{
      $('dlg-confirm').close();
      startJob(app.pendingAction || app.mode, {{ dry_run: false, confirm_flash: true }});
    }});

    $('btn-cancel-job').addEventListener('click', async () => {{
      if (app.activeJobId) {{
        await apiPost('/api/job/cancel', {{ job_id: app.activeJobId }}).catch(() => {{}});
      }}
    }});

    $('btn-open-out').addEventListener('click', async () => {{
      if (app.lastOutDir) {{
        await apiPost('/api/open-folder', {{ path: app.lastOutDir }}).catch(() => {{}});
      }}
    }});

    // Mirror dialog
    $('btn-open-mirror').addEventListener('click', () => $('dlg-mirror').showModal());
    $('btn-mirror-close').addEventListener('click', () => $('dlg-mirror').close());
    $('sel-mirror-mode').addEventListener('change', toggleMirrorFields);
    $('btn-mirror-save').addEventListener('click', async () => {{
      await apiPost('/api/state', {{
        mirror_mode: $('sel-mirror-mode').value,
        custom_mirror_prefix: $('inp-mirror-custom').value.trim(),
        proxy_url: $('inp-mirror-proxy').value.trim(),
      }});
      await reloadBootstrapQuiet();
      $('dlg-mirror').close();
    }});
    $('btn-probe-mirrors').addEventListener('click', async () => {{
      $('probe-status').textContent = '正在并发测速（约 3～6 秒）…';
      $('btn-probe-mirrors').disabled = true;
      try {{
        const res = await apiPost('/api/probe-mirrors', {{
          custom_prefix: $('inp-mirror-custom').value.trim(),
          proxy_url: $('inp-mirror-proxy').value.trim(),
        }});
        $('probe-results').innerHTML = res.results.map((r) =>
          `<div>${{r.ok ? '✅' : '⚠️'}} <b>${{escapeHtml(r.mode)}}</b>：${{r.ok ? `${{r.latency_ms}} ms` : escapeHtml(r.error || '超时')}}</div>`
        ).join('');
        if (res.fastest) {{
          $('sel-mirror-mode').value = res.fastest;
          toggleMirrorFields();
          $('probe-status').textContent = `已自动选中最快源：${{res.fastest}}（点保存生效）`;
        }} else {{
          $('probe-status').textContent = '当前均未连通，请改用本地代理或离线模式';
        }}
      }} catch (err) {{
        $('probe-status').textContent = '测速出错：' + err.message;
      }} finally {{
        $('btn-probe-mirrors').disabled = false;
      }}
    }});

    // Toolbox dialog
    $('btn-open-tools').addEventListener('click', () => $('dlg-tools').showModal());
    $('btn-tools-close').addEventListener('click', () => $('dlg-tools').close());
    $('btn-tool-toolkit').addEventListener('click', () => {{
      $('dlg-tools').close();
      goStep(4);
      startJob('sync_toolkit', {{ ssh_host: $('inp-tool-ssh').value.trim(), dry_run: false }});
    }});
    $('btn-tool-blackbox').addEventListener('click', () => {{
      $('dlg-tools').close();
      goStep(4);
      startJob('blackbox_logs', {{ ssh_host: $('inp-tool-ssh').value.trim(), dry_run: false }});
    }});

    // Init
    (async () => {{
      try {{
        await reloadBootstrapQuiet();
        await refreshEdl();
        setInterval(refreshEdl, 4500);
      }} catch (err) {{
        $('host-summary').textContent = '初始化失败：' + err.message;
      }}
    }})();
  </script>
</body>
</html>
"""
