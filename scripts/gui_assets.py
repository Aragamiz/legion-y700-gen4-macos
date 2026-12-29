# SPDX-License-Identifier: BSD-2-Clause-Patent
"""macOS-style HTML/CSS/JS frontend for Lenovo Legion Y700 Gen 4 (TB322FC / elden) wizard.

Designed to match native macOS System Settings / Setup Assistant aesthetics:
  - Translucent left sidebar (uses real NSVisualEffectView vibrancy inside EldenWizard.app)
  - Inset grouped white/graphite cards with hairline separators
  - Authentic Apple system colors (Light & Dark via color-scheme + light-dark() + media fallback)
  - Native <dialog> modal sheets with overscroll-behavior: contain and safe autofocus
  - High-contrast accent-color form controls with @supports fallback
"""
from __future__ import annotations

import json


def render_gui_html(*, session_token: str, release_tag: str) -> str:
    """Render the self-contained macOS-style step-by-step wizard page."""
    token_json = json.dumps(session_token)
    tag_json = json.dumps(release_tag)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <title>Y700 四代安装向导</title>
  <style>
    :root {{
      /* MANDATORY: Match macOS Light / Dark appearance natively */
      color-scheme: light dark;

      /* Apple macOS System Palette — Light */
      --win-bg-l: #f5f5f7;
      --sidebar-bg-l: rgba(235, 235, 240, 0.84);
      --sidebar-native-l: rgba(242, 242, 246, 0.56);
      --card-bg-l: #ffffff;
      --field-bg-l: #ffffff;
      --subtle-bg-l: rgba(0, 0, 0, 0.04);
      --hover-bg-l: rgba(0, 0, 0, 0.055);
      --sep-l: rgba(0, 0, 0, 0.09);
      --divider-l: rgba(0, 0, 0, 0.065);
      --text-l: #1d1d1f;
      --text-2-l: #6e6e73;
      --text-3-l: #86868b;

      --blue-l: #007aff;
      --blue-hover-l: #0071e3;
      --green-l: #1e8e3e;
      --green-dot-l: #34c759;
      --green-bg-l: rgba(52, 199, 89, 0.14);
      --orange-l: #c25e00;
      --orange-dot-l: #ff9500;
      --orange-bg-l: rgba(255, 149, 0, 0.14);
      --red-l: #d70015;
      --red-dot-l: #ff3b30;
      --red-bg-l: rgba(255, 59, 48, 0.13);
      --purple-l: #af52de;

      /* Apple macOS System Palette — Dark */
      --win-bg-d: #1e1e1e;
      --sidebar-bg-d: rgba(38, 38, 40, 0.88);
      --sidebar-native-d: rgba(34, 34, 37, 0.52);
      --card-bg-d: #2a2a2c;
      --field-bg-d: #232325;
      --subtle-bg-d: rgba(255, 255, 255, 0.06);
      --hover-bg-d: rgba(255, 255, 255, 0.09);
      --sep-d: rgba(255, 255, 255, 0.11);
      --divider-d: rgba(255, 255, 255, 0.08);
      --text-d: #f5f5f7;
      --text-2-d: #98989d;
      --text-3-d: #6e6e73;

      --blue-d: #0a84ff;
      --blue-hover-d: #3397ff;
      --green-d: #30d158;
      --green-dot-d: #30d158;
      --green-bg-d: rgba(48, 209, 88, 0.16);
      --orange-d: #ff9f0a;
      --orange-dot-d: #ff9f0a;
      --orange-bg-d: rgba(255, 159, 10, 0.17);
      --red-d: #ff453a;
      --red-dot-d: #ff453a;
      --red-bg-d: rgba(255, 69, 58, 0.17);
      --purple-d: #bf5af2;

      /* Active tokens (Light default + @media dark fallback + light-dark() progressive enhancement) */
      --win-bg: var(--win-bg-l);
      --sidebar-bg: var(--sidebar-bg-l);
      --sidebar-native: var(--sidebar-native-l);
      --card-bg: var(--card-bg-l);
      --field-bg: var(--field-bg-l);
      --subtle-bg: var(--subtle-bg-l);
      --hover-bg: var(--hover-bg-l);
      --sep: var(--sep-l);
      --divider: var(--divider-l);
      --text: var(--text-l);
      --text-2: var(--text-2-l);
      --text-3: var(--text-3-l);
      --blue: var(--blue-l);
      --blue-hover: var(--blue-hover-l);
      --green: var(--green-l);
      --green-dot: var(--green-dot-l);
      --green-bg: var(--green-bg-l);
      --orange: var(--orange-l);
      --orange-dot: var(--orange-dot-l);
      --orange-bg: var(--orange-bg-l);
      --red: var(--red-l);
      --red-dot: var(--red-dot-l);
      --red-bg: var(--red-bg-l);
      --purple: var(--purple-l);

      --shadow-card: 0 1px 2px rgba(0, 0, 0, 0.04);
      --shadow-btn: 0 0.5px 1px rgba(0, 0, 0, 0.12);
      --radius-card: 10px;
      --radius-ctrl: 7px;

      accent-color: var(--blue);
    }}

    @media (prefers-color-scheme: dark) {{
      :root {{
        --win-bg: var(--win-bg-d);
        --sidebar-bg: var(--sidebar-bg-d);
        --sidebar-native: var(--sidebar-native-d);
        --card-bg: var(--card-bg-d);
        --field-bg: var(--field-bg-d);
        --subtle-bg: var(--subtle-bg-d);
        --hover-bg: var(--hover-bg-d);
        --sep: var(--sep-d);
        --divider: var(--divider-d);
        --text: var(--text-d);
        --text-2: var(--text-2-d);
        --text-3: var(--text-3-d);
        --blue: var(--blue-d);
        --blue-hover: var(--blue-hover-d);
        --green: var(--green-d);
        --green-dot: var(--green-dot-d);
        --green-bg: var(--green-bg-d);
        --orange: var(--orange-d);
        --orange-dot: var(--orange-dot-d);
        --orange-bg: var(--orange-bg-d);
        --red: var(--red-d);
        --red-dot: var(--red-dot-d);
        --red-bg: var(--red-bg-d);
        --purple: var(--purple-d);
        --shadow-card: inset 0 0.5px 0 rgba(255, 255, 255, 0.06);
        --shadow-btn: 0 0.5px 1px rgba(0, 0, 0, 0.45);
      }}
    }}

    @supports (color: light-dark(white, black)) {{
      :root {{
        --win-bg: light-dark(var(--win-bg-l), var(--win-bg-d));
        --sidebar-bg: light-dark(var(--sidebar-bg-l), var(--sidebar-bg-d));
        --sidebar-native: light-dark(var(--sidebar-native-l), var(--sidebar-native-d));
        --card-bg: light-dark(var(--card-bg-l), var(--card-bg-d));
        --field-bg: light-dark(var(--field-bg-l), var(--field-bg-d));
        --subtle-bg: light-dark(var(--subtle-bg-l), var(--subtle-bg-d));
        --hover-bg: light-dark(var(--hover-bg-l), var(--hover-bg-d));
        --sep: light-dark(var(--sep-l), var(--sep-d));
        --divider: light-dark(var(--divider-l), var(--divider-d));
        --text: light-dark(var(--text-l), var(--text-d));
        --text-2: light-dark(var(--text-2-l), var(--text-2-d));
        --text-3: light-dark(var(--text-3-l), var(--text-3-d));
        --blue: light-dark(var(--blue-l), var(--blue-d));
        --blue-hover: light-dark(var(--blue-hover-l), var(--blue-hover-d));
        --green: light-dark(var(--green-l), var(--green-d));
        --green-dot: light-dark(var(--green-dot-l), var(--green-dot-d));
        --green-bg: light-dark(var(--green-bg-l), var(--green-bg-d));
        --orange: light-dark(var(--orange-l), var(--orange-d));
        --orange-dot: light-dark(var(--orange-dot-l), var(--orange-dot-d));
        --orange-bg: light-dark(var(--orange-bg-l), var(--orange-bg-d));
        --red: light-dark(var(--red-l), var(--red-d));
        --red-dot: light-dark(var(--red-dot-l), var(--red-dot-d));
        --red-bg: light-dark(var(--red-bg-l), var(--red-bg-d));
        --purple: light-dark(var(--purple-l), var(--purple-d));
      }}
    }}

    * {{ box-sizing: border-box; }}

    html, body {{
      margin: 0;
      height: 100%;
      overflow: hidden;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      font-size: 13.5px;
      line-height: 1.48;
      color: var(--text);
      background: var(--win-bg);
      -webkit-font-smoothing: antialiased;
      accent-color: var(--blue);
      user-select: none;
    }}

    input, textarea, pre, code, .selectable {{
      user-select: text;
    }}

    body.native-mac {{
      background: transparent;
    }}

    /* macOS Split-View Window Layout */
    .window {{
      display: grid;
      grid-template-columns: 242px 1fr;
      height: 100vh;
      width: 100vw;
    }}

    @media (max-width: 780px) {{
      html, body {{ overflow: auto; }}
      .window {{ grid-template-columns: 1fr; height: auto; min-height: 100vh; }}
    }}

    /* Left Translucent Sidebar (macOS System Settings) */
    .sidebar {{
      display: flex;
      flex-direction: column;
      background: var(--sidebar-bg);
      border-right: 1px solid var(--sep);
      padding: 16px 12px 14px;
      backdrop-filter: blur(24px) saturate(180%);
      -webkit-backdrop-filter: blur(24px) saturate(180%);
      overflow-y: auto;
    }}

    body.native-mac .sidebar {{
      background: var(--sidebar-native);
      padding-top: 42px; /* Reserve macOS traffic lights */
    }}

    .sidebar-brand {{
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 4px 8px 14px;
      margin-bottom: 6px;
      border-bottom: 1px solid var(--divider);
    }}

    .app-icon {{
      width: 36px;
      height: 36px;
      border-radius: 9px;
      background: linear-gradient(150deg, #32a8ff 0%, #007aff 52%, #5856d6 100%);
      color: #fff;
      display: grid;
      place-items: center;
      font-weight: 700;
      font-size: 14px;
      letter-spacing: -0.02em;
      box-shadow: 0 2px 8px rgba(0, 122, 255, 0.30), inset 0 0.5px 0 rgba(255, 255, 255, 0.45);
      flex-shrink: 0;
    }}

    .sidebar-brand h1 {{
      margin: 0;
      font-size: 14px;
      font-weight: 600;
      letter-spacing: -0.01em;
      line-height: 1.25;
    }}

    .sidebar-brand .ver {{
      font-size: 11px;
      color: var(--text-2);
      margin-top: 1px;
    }}

    .nav-label {{
      font-size: 11px;
      font-weight: 600;
      color: var(--text-3);
      padding: 8px 10px 4px;
      letter-spacing: 0.01em;
    }}

    .stepper {{
      display: flex;
      flex-direction: column;
      gap: 3px;
    }}

    .step-chip {{
      display: flex;
      align-items: center;
      gap: 10px;
      width: 100%;
      padding: 8px 10px;
      border: none;
      border-radius: 8px;
      background: transparent;
      color: var(--text);
      font: inherit;
      text-align: left;
      cursor: pointer;
      transition: background 0.12s ease, color 0.12s ease;
    }}

    .step-chip:hover {{
      background: var(--hover-bg);
    }}

    .step-chip.active {{
      background: var(--blue);
      color: #ffffff;
    }}

    .step-chip.active .step-sub {{
      color: rgba(255, 255, 255, 0.80);
    }}

    .step-num {{
      width: 22px;
      height: 22px;
      border-radius: 50%;
      display: grid;
      place-items: center;
      font-size: 11.5px;
      font-weight: 700;
      background: var(--subtle-bg);
      color: var(--text-2);
      flex-shrink: 0;
    }}

    .step-chip.active .step-num {{
      background: rgba(255, 255, 255, 0.24);
      color: #ffffff;
    }}

    .step-chip.done .step-num {{
      background: var(--green-dot);
      color: #ffffff;
    }}

    .step-title {{
      font-size: 13px;
      font-weight: 500;
      line-height: 1.2;
    }}

    .step-sub {{
      font-size: 11px;
      color: var(--text-2);
      margin-top: 1px;
    }}

    .sidebar-spacer {{ flex: 1; }}

    .status-group {{
      background: var(--subtle-bg);
      border: 1px solid var(--divider);
      border-radius: 9px;
      padding: 8px 10px;
      display: flex;
      flex-direction: column;
      gap: 7px;
      margin-bottom: 10px;
    }}

    .status-row {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-size: 11.5px;
    }}

    .status-row .lbl {{ color: var(--text-2); }}

    .status-pill {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-weight: 600;
      font-size: 11.5px;
    }}

    .status-pill.ok {{ color: var(--green); }}
    .status-pill.warn {{ color: var(--orange); }}

    .dot {{
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: currentColor;
      display: inline-block;
      flex-shrink: 0;
    }}

    .sidebar-tools {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px;
    }}

    .sidebar-btn {{
      padding: 6px 8px;
      border-radius: 7px;
      border: 1px solid var(--sep);
      background: var(--card-bg);
      color: var(--text);
      font: inherit;
      font-size: 11.5px;
      font-weight: 500;
      cursor: pointer;
      text-align: center;
      box-shadow: var(--shadow-btn);
      transition: background 0.12s ease;
    }}

    .sidebar-btn:hover {{
      background: var(--hover-bg);
    }}

    /* Right Main Content Pane */
    .main-pane {{
      display: flex;
      flex-direction: column;
      min-width: 0;
      height: 100vh;
      background: var(--win-bg);
    }}

    @media (max-width: 780px) {{
      .main-pane {{ height: auto; }}
    }}

    /* Draggable macOS Unified Toolbar Strip */
    .titlebar {{
      height: 44px;
      flex-shrink: 0;
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 24px;
      border-bottom: 1px solid var(--divider);
      background: var(--win-bg);
    }}

    .titlebar-title {{
      font-size: 13.5px;
      font-weight: 600;
      color: var(--text);
      letter-spacing: -0.01em;
    }}

    .titlebar-meta {{
      font-size: 11.5px;
      color: var(--text-2);
    }}

    .scroll-body {{
      flex: 1;
      overflow-y: auto;
      padding: 20px 26px 26px;
    }}

    .content-inner {{
      max-width: 760px;
      margin: 0 auto;
    }}

    .panel-head {{
      margin-bottom: 16px;
    }}

    .panel-head h2 {{
      margin: 0 0 3px;
      font-size: 20px;
      font-weight: 700;
      letter-spacing: -0.02em;
    }}

    .panel-head p {{
      margin: 0;
      font-size: 13px;
      color: var(--text-2);
    }}

    .hidden {{ display: none !important; }}

    /* macOS Inset Grouped Cards */
    .group-title {{
      font-size: 12px;
      font-weight: 600;
      color: var(--text-2);
      margin: 14px 0 6px 4px;
    }}

    .card {{
      background: var(--card-bg);
      border: 1px solid var(--sep);
      border-radius: var(--radius-card);
      padding: 15px 16px;
      margin-bottom: 14px;
      box-shadow: var(--shadow-card);
    }}

    .card-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      margin-bottom: 12px;
    }}

    .card-head h3 {{
      margin: 0;
      font-size: 14px;
      font-weight: 600;
      letter-spacing: -0.01em;
    }}

    /* Mode & OS Choice Cards (macOS Tile Style) */
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }}

    .grid-3 {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
    }}

    @media (max-width: 660px) {{
      .grid-2, .grid-3 {{ grid-template-columns: 1fr; }}
    }}

    .choice-card {{
      position: relative;
      display: flex;
      flex-direction: column;
      gap: 6px;
      padding: 15px;
      border-radius: var(--radius-card);
      border: 1.5px solid var(--sep);
      background: var(--card-bg);
      color: var(--text);
      text-align: left;
      cursor: pointer;
      font: inherit;
      box-shadow: var(--shadow-card);
      transition: border-color 0.14s ease, box-shadow 0.14s ease, background 0.14s ease;
    }}

    .choice-card:hover {{
      border-color: color-mix(in srgb, var(--blue) 55%, var(--sep));
    }}

    .choice-card.selected {{
      border-color: var(--blue);
      box-shadow: 0 0 0 3px color-mix(in srgb, var(--blue) 18%, transparent);
    }}

    .badge {{
      align-self: flex-start;
      font-size: 11px;
      font-weight: 600;
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--green-bg);
      color: var(--green);
    }}

    .badge.info {{
      background: color-mix(in srgb, var(--blue) 14%, transparent);
      color: var(--blue);
    }}

    .badge.warn {{
      background: var(--orange-bg);
      color: var(--orange);
    }}

    .choice-card h3 {{
      margin: 2px 0 0;
      font-size: 14.5px;
      font-weight: 600;
      letter-spacing: -0.01em;
    }}

    .choice-card p {{
      margin: 0;
      font-size: 12.5px;
      color: var(--text-2);
    }}

    .choice-card ul {{
      margin: 4px 0 0;
      padding-left: 16px;
      font-size: 12px;
      color: var(--text-2);
    }}

    /* macOS Callouts / Banners */
    .callout {{
      border-radius: var(--radius-card);
      padding: 11px 14px;
      border: 1px solid var(--sep);
      background: var(--subtle-bg);
      font-size: 12.5px;
      margin-bottom: 12px;
    }}

    .callout.ok {{
      background: var(--green-bg);
      border-color: color-mix(in srgb, var(--green-dot) 30%, transparent);
    }}

    .callout.warn {{
      background: var(--orange-bg);
      border-color: color-mix(in srgb, var(--orange-dot) 32%, transparent);
    }}

    .callout.danger {{
      background: var(--red-bg);
      border-color: color-mix(in srgb, var(--red-dot) 32%, transparent);
    }}

    /* Form Controls (macOS Style) */
    .field {{
      margin-bottom: 11px;
    }}

    .field:last-child {{ margin-bottom: 0; }}

    .field label {{
      display: block;
      font-size: 12.5px;
      font-weight: 500;
      margin-bottom: 4px;
      color: var(--text);
    }}

    .hint {{
      font-size: 11.5px;
      color: var(--text-2);
      margin-top: 3px;
    }}

    .input-row {{
      display: flex;
      gap: 8px;
      align-items: center;
    }}

    input[type="text"], input[type="password"], select {{
      width: 100%;
      height: 31px;
      padding: 0 10px;
      border-radius: var(--radius-ctrl);
      border: 1px solid var(--sep);
      background: var(--field-bg);
      color: var(--text);
      font: inherit;
      font-size: 13px;
      box-shadow: inset 0 0.5px 1px rgba(0, 0, 0, 0.04);
    }}

    input[type="text"]:focus, input[type="password"]:focus, select:focus {{
      outline: none;
      border-color: var(--blue);
      box-shadow: 0 0 0 3px color-mix(in srgb, var(--blue) 22%, transparent);
    }}

    .check-label {{
      display: flex;
      align-items: flex-start;
      gap: 8px;
      font-size: 13px;
      cursor: pointer;
      margin: 7px 0;
    }}

    .check-label input[type="checkbox"] {{
      margin-top: 2px;
      width: 15px;
      height: 15px;
      flex-shrink: 0;
      accent-color: var(--blue);
    }}

    /* macOS Push Buttons */
    .btn {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 5px;
      height: 30px;
      padding: 0 13px;
      border-radius: var(--radius-ctrl);
      border: 1px solid var(--sep);
      background: var(--card-bg);
      color: var(--text);
      font: inherit;
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;
      white-space: nowrap;
      box-shadow: var(--shadow-btn);
      transition: filter 0.1s ease, background 0.1s ease, opacity 0.12s ease;
    }}

    .btn:hover:not(:disabled) {{
      background: var(--hover-bg);
    }}

    .btn:disabled {{
      opacity: 0.45;
      cursor: not-allowed;
    }}

    .btn.primary {{
      border-color: transparent;
      background: linear-gradient(180deg, color-mix(in srgb, var(--blue) 88%, #ffffff) 0%, var(--blue) 100%);
      color: #ffffff;
      box-shadow: 0 1px 2px rgba(0, 122, 255, 0.28), inset 0 0.5px 0 rgba(255, 255, 255, 0.22);
    }}

    .btn.primary:hover:not(:disabled) {{
      background: var(--blue-hover);
    }}

    .btn.danger {{
      border-color: transparent;
      background: var(--red-dot);
      color: #ffffff;
    }}

    .btn.sm {{
      height: 26px;
      padding: 0 10px;
      font-size: 12px;
    }}

    /* macOS Segmented Control */
    .segmented {{
      display: inline-flex;
      padding: 2px;
      border-radius: 8px;
      background: var(--subtle-bg);
      border: 1px solid var(--divider);
      gap: 2px;
      margin-bottom: 10px;
    }}

    .segmented button {{
      border: none;
      background: transparent;
      color: var(--text);
      font: inherit;
      font-size: 12px;
      font-weight: 500;
      padding: 4px 11px;
      border-radius: 6px;
      cursor: pointer;
      transition: background 0.12s ease, box-shadow 0.12s ease;
    }}

    .segmented button:hover {{
      background: var(--hover-bg);
    }}

    .segmented button.active {{
      background: var(--card-bg);
      box-shadow: 0 1px 2px rgba(0, 0, 0, 0.10);
    }}

    /* Pinned Bottom macOS Setup Assistant Action Bar */
    .bottom-bar {{
      height: 56px;
      flex-shrink: 0;
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 26px;
      border-top: 1px solid var(--sep);
      background: var(--win-bg);
    }}

    /* macOS Disk Utility Style Storage Bar */
    .storage-bar {{
      display: flex;
      height: 24px;
      border-radius: 6px;
      overflow: hidden;
      background: var(--subtle-bg);
      border: 1px solid var(--sep);
      margin: 8px 0 10px;
      gap: 1px;
    }}

    .storage-seg {{
      display: flex;
      align-items: center;
      justify-content: center;
      color: #ffffff;
      font-size: 11px;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
      overflow: hidden;
      transition: width 0.16s ease;
    }}

    .seg-android {{ background: #34c759; }}
    .seg-linux {{ background: #af52de; }}
    .seg-shared {{ background: #ff9500; }}
    .seg-macos {{ background: #007aff; }}

    .legend {{
      display: flex;
      flex-wrap: wrap;
      gap: 14px;
      font-size: 12px;
      font-variant-numeric: tabular-nums;
      margin-bottom: 12px;
      color: var(--text-2);
    }}

    .legend b {{ color: var(--text); }}

    .legend-item {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }}

    .swatch {{
      width: 9px;
      height: 9px;
      border-radius: 50%;
      display: inline-block;
    }}

    .slider-row {{
      display: grid;
      grid-template-columns: 132px 1fr 112px;
      align-items: center;
      gap: 12px;
      margin-bottom: 8px;
      font-variant-numeric: tabular-nums;
    }}

    .slider-row strong {{
      text-align: right;
      font-size: 12.5px;
      font-weight: 600;
    }}

    input[type="range"] {{
      width: 100%;
      accent-color: var(--blue);
      cursor: pointer;
    }}

    /* Fallback for older browsers without accent-color support */
    @supports not (accent-color: auto) {{
      input[type="range"] {{
        -webkit-appearance: none;
        appearance: none;
        background: transparent;
      }}
      input[type="range"]::-webkit-slider-runnable-track {{
        height: 6px;
        border-radius: 3px;
        background: var(--sep);
      }}
      input[type="range"]::-webkit-slider-thumb {{
        -webkit-appearance: none;
        height: 16px;
        width: 16px;
        border-radius: 50%;
        background: var(--blue);
        margin-top: -5px;
      }}
    }}

    /* KV Summary & 9008 Guide */
    .kv-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
      gap: 10px;
      margin-bottom: 12px;
    }}

    .kv-card {{
      padding: 10px 12px;
      border-radius: 8px;
      border: 1px solid var(--divider);
      background: var(--subtle-bg);
    }}

    .kv-card .k {{
      font-size: 11.5px;
      color: var(--text-2);
    }}

    .kv-card .v {{
      font-size: 13px;
      font-weight: 600;
      margin-top: 2px;
      word-break: break-word;
    }}

    .edl-steps {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 8px;
      margin-bottom: 12px;
    }}

    @media (max-width: 640px) {{
      .edl-steps {{ grid-template-columns: 1fr; }}
    }}

    .edl-step {{
      padding: 9px 11px;
      border-radius: 8px;
      background: var(--subtle-bg);
      border: 1px solid var(--divider);
      font-size: 12px;
      color: var(--text-2);
    }}

    .edl-step b {{
      display: block;
      margin-bottom: 2px;
      color: var(--text);
    }}

    /* Progress & Terminal Log */
    progress {{
      width: 100%;
      height: 8px;
      accent-color: var(--blue);
    }}

    pre.logbox {{
      color-scheme: dark;
      accent-color: var(--blue);
      background: #141416;
      color: #e5e5ea;
      border: 1px solid rgba(255, 255, 255, 0.10);
      border-radius: 8px;
      padding: 11px 13px;
      font-family: ui-monospace, "SF Mono", Menlo, Monaco, Consolas, monospace;
      font-size: 11.5px;
      line-height: 1.5;
      max-height: 260px;
      overflow: auto;
      white-space: pre-wrap;
      word-break: break-word;
      margin: 8px 0 0;
    }}

    details summary {{
      cursor: pointer;
      font-size: 12.5px;
      font-weight: 500;
      color: var(--blue);
    }}

    /* Native macOS Sheet Dialogs */
    dialog {{
      border: 1px solid var(--sep);
      border-radius: 14px;
      background: var(--card-bg);
      color: var(--text);
      max-width: min(490px, calc(100vw - 32px));
      width: 100%;
      padding: 20px 22px;
      box-shadow: 0 22px 58px rgba(0, 0, 0, 0.30);
      overscroll-behavior: contain;
    }}

    dialog::backdrop {{
      background: rgba(0, 0, 0, 0.36);
      backdrop-filter: blur(4px);
      overscroll-behavior: contain;
    }}

    dialog h3 {{
      margin: 0 0 6px;
      font-size: 16px;
      font-weight: 700;
      letter-spacing: -0.01em;
    }}

    .dialog-actions {{
      display: flex;
      justify-content: flex-end;
      gap: 8px;
      margin-top: 16px;
    }}
  </style>
</head>
<body>
  <div class="window">
    <!-- Left macOS Translucent Sidebar -->
    <aside class="sidebar">
      <div class="sidebar-brand" data-drag-region>
        <div class="app-icon" aria-hidden="true">Y7</div>
        <div>
          <h1>Y700 四代安装向导</h1>
          <div class="ver" id="sidebar-ver">原生 macOS & 多系统</div>
        </div>
      </div>

      <div class="nav-label">安装流程</div>
      <nav class="stepper" aria-label="安装步骤">
        <button type="button" class="step-chip active" data-step="1">
          <span class="step-num">1</span>
          <span><div class="step-title">选择模式</div><div class="step-sub">安装 / 更新 / 还原</div></span>
        </button>
        <button type="button" class="step-chip" data-step="2">
          <span class="step-num">2</span>
          <span><div class="step-title">环境与备份</div><div class="step-sub">体检与 9008 留存</div></span>
        </button>
        <button type="button" class="step-chip" data-step="3">
          <span class="step-num">3</span>
          <span><div class="step-title">系统与空间</div><div class="step-sub">单/双/三系统比例</div></span>
        </button>
        <button type="button" class="step-chip" data-step="4">
          <span class="step-num">4</span>
          <span><div class="step-title">确认并执行</div><div class="step-sub">干跑门禁与进度</div></span>
        </button>
      </nav>

      <div class="sidebar-spacer"></div>

      <div class="status-group">
        <div class="status-row">
          <span class="lbl">绿锁密钥</span>
          <span id="pill-key" class="status-pill ok"><span class="dot"></span> 公开 AOSP 绿锁密钥已内置</span>
        </div>
        <div class="status-row">
          <span class="lbl">高通 9008</span>
          <span id="pill-edl" class="status-pill warn"><span class="dot"></span> 检测中…</span>
        </div>
      </div>

      <div class="sidebar-tools">
        <button type="button" class="sidebar-btn" id="btn-open-mirror">镜像加速</button>
        <button type="button" class="sidebar-btn" id="btn-open-tools">工具与日志</button>
      </div>
    </aside>

    <!-- Right Main Pane -->
    <div class="main-pane">
      <header class="titlebar" data-drag-region>
        <span class="titlebar-title" id="toolbar-title">第 1 步 · 选择模式</span>
        <span class="titlebar-meta" id="host-summary">正在读取本机环境…</span>
      </header>

      <main class="scroll-body">
        <div class="content-inner">
          <!-- STEP 1: Choose Mode -->
          <section id="step-1">
            <div class="panel-head">
              <h2>你想给平板做什么？</h2>
              <p>首次装机推荐左上角第一张卡片：电脑仅用 6 秒送入触控安装器，后面全在平板 3K 屏幕上点选完成。</p>
            </div>

            <div class="grid-2" id="mode-cards">
              <button type="button" class="choice-card selected" data-mode="tablet_installer">
                <span class="badge">推荐 · Win / Mac / Linux 通用</span>
                <h3>首次安装 · 平板 3K 触控安装器</h3>
                <p>最省心！无需手动提取固件，也不必装 Linux / WSL2。6 秒刷入后直接在平板屏幕选单/双/三系统、调空间比例，连 Wi-Fi 全自动装完。</p>
                <ul>
                  <li>内置公开 AOSP 绿锁密钥，支持免解 BL</li>
                  <li>只写 1 个引导分区，绝不触碰原厂底层保护区</li>
                </ul>
              </button>

              <button type="button" class="choice-card" data-mode="pc_install">
                <span class="badge info">Mac / Linux 电脑全量打包</span>
                <h3>首次安装 · 电脑端离线组装与直刷</h3>
                <p>适合希望在电脑上按自定义比例提前打包好双系统 / 含 Mainline Linux 三系统镜像，再一次刷入平板。</p>
                <ul>
                  <li>拖动滑块分配 Android / Linux / macOS 空间</li>
                  <li>自动注入本机原厂固件并跑完整安全体检</li>
                </ul>
              </button>

              <button type="button" class="choice-card" data-mode="update_macos">
                <span class="badge info">已装过 macOS 专用</span>
                <h3>无损更新 macOS（免 9008）</h3>
                <p>通过 Wi-Fi / 局域网 1 分钟推送新版内核与驱动，保留全部个人数据，启动异常自动回退旧版。</p>
              </button>

              <button type="button" class="choice-card" data-mode="restore_android">
                <span class="badge warn">随时可退回</span>
                <h3>1 分钟还原原厂安卓</h3>
                <p>把备份的原厂引导和分区表完整写回平板并逐字节校验，将全部存储空间还给安卓系统。</p>
              </button>
            </div>

            <div id="win-note" class="callout warn hidden" style="margin-top: 12px;">
              <strong>提示：当前电脑为 Windows</strong><br>
              推荐保持选择「首次安装 · 平板 3K 触控安装器」，无需 WSL2 即可完成全套安装。
            </div>
          </section>

          <!-- STEP 2: Environment, 9008 & Backup -->
          <section id="step-2" class="hidden">
            <div class="panel-head">
              <h2>环境检测与原厂备份</h2>
              <p>公开 AOSP 绿锁密钥已内置免下载。选好引导文件和原厂备份即可自动体检机型容量与绿锁状态。</p>
            </div>

            <div class="kv-grid">
              <div class="kv-card"><div class="k">本机环境</div><div class="v" id="env-os">-</div></div>
              <div class="kv-card"><div class="k">公开 AOSP 绿锁密钥</div><div class="v" id="env-key" style="color: var(--green);">已内置免下载</div></div>
              <div class="kv-card"><div class="k">当前下载加速源</div><div class="v" id="env-mirror">-</div></div>
              <div class="kv-card"><div class="k">平板 9008 状态</div><div class="v" id="env-edl">检测中…</div></div>
            </div>

            <div id="env-missing-box" class="callout warn hidden"></div>

            <div class="card" id="sec-firehose">
              <div class="card-head">
                <h3>高通 9008 连接与一键只读备份</h3>
                <button type="button" class="btn sm" id="btn-refresh-edl">刷新检测</button>
              </div>

              <div class="edl-steps">
                <div class="edl-step"><b>① 彻底关机</b>长按「电源 + 音量减」约 10 秒黑屏松手</div>
                <div class="edl-step"><b>② 按住音量加插线</b>只按住「音量加」直连电脑原生 USB 口</div>
                <div class="edl-step"><b>③ 等待亮绿灯</b>保持 3～5 秒松手（黑屏正常），左下亮绿灯即连上</div>
              </div>

              <div class="field">
                <label for="inp-firehose">Firehose 引导文件（prog_firehose_ddr.elf）</label>
                <div class="input-row">
                  <input type="text" id="inp-firehose" placeholder="点击右侧按钮选择 prog_firehose_ddr.elf">
                  <button type="button" class="btn" data-pick="inp-firehose" data-kind="file">选取…</button>
                </div>
              </div>

              <div style="display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:10px; padding-top:8px; border-top:1px solid var(--divider); margin-top:10px;">
                <div>
                  <strong style="font-size:12.5px;">还没备份原厂分区表和引导？</strong>
                  <div class="hint">纯只读操作，不会改动平板任何数据；自动保存至 <code>~/EldenMacOS-Work/backups/</code>。</div>
                </div>
                <div style="display:flex; gap:8px;">
                  <button type="button" class="btn sm" id="btn-backup-dry">预演备份</button>
                  <button type="button" class="btn primary sm" id="btn-backup-run">一键 9008 只读备份</button>
                </div>
              </div>
            </div>

            <div class="card" id="sec-backups">
              <div class="card-head">
                <h3>原厂备份文件</h3>
                <button type="button" class="btn sm" id="btn-inspect-files">立即体检</button>
              </div>

              <div class="field" id="fld-stock-boot">
                <label for="inp-stock-boot">原厂引导备份（boot_a.img / boot_b.img，约 96 MB）</label>
                <div class="input-row">
                  <input type="text" id="inp-stock-boot" placeholder="选择原厂 boot_a.img">
                  <button type="button" class="btn" data-pick="inp-stock-boot" data-kind="file">选取…</button>
                </div>
              </div>

              <div class="field" id="fld-gpt0">
                <label for="inp-gpt0">原厂分区表备份（gpt_main0.bin）</label>
                <div class="input-row">
                  <input type="text" id="inp-gpt0" placeholder="选择原厂 gpt_main0.bin">
                  <button type="button" class="btn" data-pick="inp-gpt0" data-kind="file">选取…</button>
                </div>
              </div>

              <div class="field hidden" id="fld-gpt0-bak">
                <label for="inp-gpt0-bak">原厂备份分区表（gpt_backup0.bin，可选，还原原厂推荐选上）</label>
                <div class="input-row">
                  <input type="text" id="inp-gpt0-bak" placeholder="可选：选择 gpt_backup0.bin">
                  <button type="button" class="btn" data-pick="inp-gpt0-bak" data-kind="file">选取…</button>
                </div>
              </div>

              <details style="margin-top: 8px;">
                <summary>高级选项：B 槽机型或已解锁 Bootloader</summary>
                <div style="margin-top: 10px;">
                  <div class="field">
                    <label for="sel-slot">当前安卓激活槽位（绝大多数机器默认 A 槽）</label>
                    <select id="sel-slot">
                      <option value="a">A 槽（默认 boot_a）</option>
                      <option value="b">B 槽（boot_b，需额外提供 gpt_main4.bin）</option>
                    </select>
                  </div>
                  <div class="field hidden" id="fld-gpt4">
                    <label for="inp-gpt4">LUN4 分区表备份（gpt_main4.bin）</label>
                    <div class="input-row">
                      <input type="text" id="inp-gpt4" placeholder="选择 gpt_main4.bin">
                      <button type="button" class="btn" data-pick="inp-gpt4" data-kind="file">选取…</button>
                    </div>
                  </div>
                  <label class="check-label">
                    <input type="checkbox" id="chk-unlocked-bl">
                    <span><span>我的平板已解锁 Bootloader（跳过绿锁签名）</span></span>
                  </label>
                </div>
              </details>

              <div id="inspect-result" class="callout ok hidden" style="margin-top: 10px; margin-bottom: 0;"></div>
            </div>

            <div class="card hidden" id="sec-update-inputs">
              <div class="card-head"><h3>无损更新所需文件</h3></div>
              <div class="field">
                <label for="inp-upd-fw">本机 10 个专有固件目录</label>
                <div class="input-row">
                  <input type="text" id="inp-upd-fw" placeholder="选择固件文件夹">
                  <button type="button" class="btn" data-pick="inp-upd-fw" data-kind="dir">选取…</button>
                </div>
              </div>
              <div class="field">
                <label for="inp-upd-disk">上次组装缓存的系统盘（disk.img）</label>
                <div class="input-row">
                  <input type="text" id="inp-upd-disk" placeholder="选择 disk.img">
                  <button type="button" class="btn" data-pick="inp-upd-disk" data-kind="file">选取…</button>
                </div>
              </div>
              <div class="field">
                <label for="inp-upd-inv">系统清单元数据（root-inventory.json）</label>
                <div class="input-row">
                  <input type="text" id="inp-upd-inv" placeholder="选择 root-inventory.json">
                  <button type="button" class="btn" data-pick="inp-upd-inv" data-kind="file">选取…</button>
                </div>
              </div>
            </div>
          </section>

          <!-- STEP 3: OS Selection & Custom Storage Ratio -->
          <section id="step-3" class="hidden">
            <div class="panel-head">
              <h2 id="step3-title">选择系统组合与空间比例</h2>
              <p id="step3-desc">拖动滑块自由分配每个系统的容量，容量条会实时显示分配结果。</p>
            </div>

            <div id="cfg-tablet" class="hidden">
              <div class="callout ok">
                <strong>系统组合与空间比例将在平板 3K 触控屏上直观选择</strong><br>
                电脑只需 6 秒将经过内置公开 AOSP 密钥签名的安装器写入引导分区。重启约 16 秒后，平板屏幕会亮起 3K 中文触控界面：
                <ul style="margin:5px 0 0; padding-left:16px;">
                  <li>自动只读提取本机全部原厂固件（Wi-Fi / GPU / 音频 / 传感器）；</li>
                  <li>点选双系统 / 三系统 / 纯单系统，用 <code>-16G / +16G</code> 调整空间比例；</li>
                  <li>连上 Wi-Fi 一键自动装完并生成 3K 触控开机选单。</li>
                </ul>
              </div>
              <div class="card">
                <div class="card-head"><h3>写入预览</h3></div>
                <div class="kv-grid" style="margin-bottom:0;">
                  <div class="kv-card"><div class="k">安装器镜像</div><div class="v">elden-installer-gki-v4.img</div></div>
                  <div class="kv-card"><div class="k">绿锁签名密钥</div><div class="v" style="color:var(--green);">内置公开 AOSP 密钥</div></div>
                  <div class="kv-card"><div class="k">写入范围</div><div class="v">仅引导分区（约 6 秒）</div></div>
                </div>
              </div>
            </div>

            <div id="cfg-pc" class="hidden">
              <div class="grid-3" id="os-cards" style="margin-bottom: 12px;">
                <button type="button" class="choice-card selected" data-preset="android-macos">
                  <span class="badge">推荐</span>
                  <h3>Android + macOS</h3>
                  <p>保留原厂安卓，3K 触控开机选单切换。</p>
                </button>
                <button type="button" class="choice-card" data-preset="android-linux-macos">
                  <span class="badge info">全能三系统</span>
                  <h3>Android + Linux + macOS</h3>
                  <p>自动注入本机固件的 Mainline Linux 三系统。</p>
                </button>
                <button type="button" class="choice-card" data-preset="macos-only">
                  <span class="badge info">空间最大</span>
                  <h3>纯单系统 macOS</h3>
                  <p>空间全部给 macOS，仍可随时还原安卓。</p>
                </button>
              </div>

              <div class="card" id="sec-sliders">
                <div class="card-head">
                  <h3>自定义空间分配比例</h3>
                  <select id="sel-sku" style="width:auto; height:26px; font-size:12px;">
                    <option value="256">256 GB（约 210 GiB）</option>
                    <option value="512" selected>512 GB（约 448 GiB）</option>
                    <option value="1024">1 TB（约 926 GiB）</option>
                  </select>
                </div>

                <div class="segmented" role="group" aria-label="快捷比例方案">
                  <button type="button" class="active" data-ratio="balanced">均衡推荐</button>
                  <button type="button" data-ratio="macos_big">macOS 留大</button>
                  <button type="button" data-ratio="android_big">安卓留大</button>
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
                  <label for="rng-shared">跨系统共享盘</label>
                  <input type="range" id="rng-shared" min="0" max="128" step="8" value="0">
                  <strong id="val-shared">不划分</strong>
                </div>

                <label class="check-label hidden" id="lbl-linux-rootfs" style="margin-top:10px;">
                  <input type="checkbox" id="chk-linux-rootfs" checked>
                  <span><span>自动下载零固件 Linux 7.3.6 预构建包并注入本机固件，打包直刷镜像（推荐）</span></span>
                </label>
              </div>

              <div class="card">
                <div class="card-head"><h3>本机固件与 macOS 登录账户</h3></div>
                <div class="field">
                  <label for="inp-fw-dir">本机提取的 10 个专有固件目录（必填）</label>
                  <div class="input-row">
                    <input type="text" id="inp-fw-dir" placeholder="选择固件文件夹">
                    <button type="button" class="btn" data-pick="inp-fw-dir" data-kind="dir">选取…</button>
                  </div>
                </div>
                <div class="field">
                  <label for="inp-sensors">传感器校准包 erhai-sensors.pack（可选，自动旋屏与自动亮度）</label>
                  <div class="input-row">
                    <input type="text" id="inp-sensors" placeholder="留空将自动从固件目录查找">
                    <button type="button" class="btn" data-pick="inp-sensors" data-kind="file">选取…</button>
                  </div>
                </div>
                <div class="grid-3">
                  <div class="field">
                    <label for="sel-ram">平板内存规格</label>
                    <select id="sel-ram">
                      <option value="16" selected>16 GB 内存</option>
                      <option value="12">12 GB 内存</option>
                    </select>
                  </div>
                  <div class="field">
                    <label for="inp-mac-user">macOS 用户名</label>
                    <input type="text" id="inp-mac-user" value="y700">
                  </div>
                  <div class="field">
                    <label for="inp-mac-pass">macOS 开机密码</label>
                    <input type="text" id="inp-mac-pass" value="123456">
                  </div>
                </div>
              </div>
            </div>

            <div id="cfg-update" class="hidden">
              <div class="card">
                <div class="card-head"><h3>推送方式</h3></div>
                <div class="field">
                  <label for="sel-ota-channel">传输通道</label>
                  <select id="sel-ota-channel">
                    <option value="ssh" selected>Wi-Fi / 局域网 SSH 机内原子更新（推荐）</option>
                    <option value="dbg3">USB 调试串口（DBG3）</option>
                    <option value="local_only">仅在电脑本地生成新版 BOOT.BIN</option>
                  </select>
                </div>
                <div class="field" id="fld-ssh-host">
                  <label for="inp-ssh-host">平板 SSH 地址</label>
                  <input type="text" id="inp-ssh-host" value="erhai@Lenovo-Legion-Y700-Gen-4.local">
                </div>
                <label class="check-label">
                  <input type="checkbox" id="chk-ota-reboot" checked>
                  <span><span>校验通过后自动重启生效（旧版自动保留，失败自动回滚）</span></span>
                </label>
              </div>
            </div>

            <div id="cfg-restore" class="hidden">
              <div class="card">
                <div class="card-head"><h3>还原范围</h3></div>
                <label class="check-label">
                  <input type="checkbox" id="chk-restore-gpt" checked>
                  <span><span>同时恢复原厂分区表，将全部存储空间完整还给安卓（推荐）</span></span>
                </label>
                <div class="callout ok" style="margin-top: 8px; margin-bottom: 0;">
                  写回原厂引导与分区表后会自动从平板逐字节回读并核对 SHA-256。
                </div>
              </div>
            </div>
          </section>

          <!-- STEP 4: Review & Execute -->
          <section id="step-4" class="hidden">
            <div class="panel-head">
              <h2>核对清单并执行</h2>
              <p>建议先点「仅预演试跑」确认路径与参数无误，再点「开始正式执行」。</p>
            </div>

            <div class="card">
              <div class="card-head"><h3>本次任务摘要</h3></div>
              <div id="review-kv" class="kv-grid"></div>
              <div class="callout ok" style="margin-bottom: 0;">
                <strong>安全红线保护已开启</strong>：原厂底层关键保护分区全程锁定只读；正式写机前强制通过模拟干跑与完整性体检。
              </div>
            </div>

            <div style="display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:14px;">
              <button type="button" class="btn" id="btn-run-dry">仅预演试跑（不写入平板）</button>
              <button type="button" class="btn primary" id="btn-run-real">开始正式执行</button>
              <button type="button" class="btn danger hidden" id="btn-cancel-job">中止任务</button>
              <button type="button" class="btn hidden" id="btn-open-out">在访达中显示</button>
            </div>

            <div id="job-panel" class="card hidden">
              <div class="card-head">
                <h3 id="job-step-label">准备中…</h3>
                <span id="job-percent" style="font-size:12px; color:var(--text-2); font-variant-numeric:tabular-nums;">0%</span>
              </div>
              <progress id="job-progress" max="100" value="0"></progress>
              <div id="job-banner" class="callout hidden" style="margin-top:10px; margin-bottom:0;"></div>
              <details id="log-details" open style="margin-top:10px;">
                <summary>查看实时执行日志</summary>
                <pre class="logbox" id="job-log"></pre>
              </details>
            </div>
          </section>
        </div>
      </main>

      <!-- Pinned macOS Bottom Action Bar -->
      <footer class="bottom-bar">
        <button type="button" class="btn hidden" id="btn-prev">上一步</button>
        <span id="bottom-hint" class="hint" style="margin:0;"></span>
        <button type="button" class="btn primary" id="btn-next">继续</button>
      </footer>
    </div>
  </div>

  <!-- Native Modal Sheet: Safety Confirmation -->
  <dialog id="dlg-confirm" aria-labelledby="dlg-confirm-title">
    <h3 id="dlg-confirm-title">开始写入平板前，请确认 3 项安全条件</h3>
    <p style="margin:0 0 10px; font-size:12.5px; color:var(--text-2);">勾选以下确认项后即可开始执行：</p>
    <label class="check-label">
      <input type="checkbox" class="confirm-chk">
      <span><span>平板电量 ≥ 50%，数据线直连电脑原生 USB 口（勿经过扩展坞）</span></span>
    </label>
    <label class="check-label">
      <input type="checkbox" class="confirm-chk">
      <span><span>已留存原厂备份，写入过程中不拔线、不强制重启</span></span>
    </label>
    <label class="check-label">
      <input type="checkbox" class="confirm-chk">
      <span><span>我已核对上方摘要，确认开始本次操作</span></span>
    </label>
    <div class="dialog-actions">
      <button type="button" class="btn" id="btn-dlg-cancel" autofocus>先取消</button>
      <button type="button" class="btn primary" id="btn-dlg-ok" disabled>确认开始</button>
    </div>
  </dialog>

  <!-- Native Modal Sheet: Mirror Settings -->
  <dialog id="dlg-mirror" aria-labelledby="dlg-mirror-title">
    <h3 id="dlg-mirror-title">网络下载加速与镜像设置</h3>
    <p style="margin:0 0 12px; font-size:12.5px; color:var(--text-2);">
      所有加速源都会强制核对 SHA-256 校验值与公开密钥指纹，镜像源无法篡改文件。
    </p>
    <div class="field">
      <label for="sel-mirror-mode">选择下载线路</label>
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
    <div style="display:flex; gap:8px; margin:10px 0; align-items:center;">
      <button type="button" class="btn sm" id="btn-probe-mirrors">一键测速</button>
      <span id="probe-status" class="hint" style="margin:0;"></span>
    </div>
    <div id="probe-results" style="font-size:12px;"></div>
    <div class="dialog-actions">
      <button type="button" class="btn" id="btn-mirror-close" autofocus>关闭</button>
      <button type="button" class="btn primary" id="btn-mirror-save">保存</button>
    </div>
  </dialog>

  <!-- Native Modal Sheet: Toolbox -->
  <dialog id="dlg-tools" aria-labelledby="dlg-tools-title">
    <h3 id="dlg-tools-title">配套小工具与排错日志</h3>
    <p style="margin:0 0 12px; font-size:12.5px; color:var(--text-2);">
      装好 macOS 后可一键同步 EldenStatus（菜单栏切系统）或拉取黑匣子排错日志到桌面。
    </p>
    <div class="field">
      <label for="inp-tool-ssh">平板 SSH 地址</label>
      <input type="text" id="inp-tool-ssh" value="erhai@Lenovo-Legion-Y700-Gen-4.local">
    </div>
    <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:10px;">
      <button type="button" class="btn primary sm" id="btn-tool-toolkit">同步配套工具到平板</button>
      <button type="button" class="btn sm" id="btn-tool-blackbox">拉取黑匣子日志到桌面</button>
    </div>
    <div class="dialog-actions">
      <button type="button" class="btn" id="btn-tools-close" autofocus>关闭</button>
    </div>
  </dialog>

  <script>
    const TOKEN = {token_json};
    const RELEASE_TAG = {tag_json};
    const NATIVE_BRIDGE = (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.eldenNative) || null;
    if (NATIVE_BRIDGE) {{
      document.body.classList.add('native-mac');
    }}

    const app = {{
      step: 1,
      mode: 'tablet_installer',
      preset: 'android-macos',
      skuGb: 512,
      env: null,
      state: null,
      mirrors: {{}},
      edl: {{ connected: false, details: '' }},
      activeJobId: null,
      jobNextIdx: 0,
      jobPollTimer: null,
      lastOutDir: '',
      pendingAction: null,
      nativePickResolvers: {{}},
    }};

    window.__eldenNativeCallback = function(reqId, payload) {{
      const fn = app.nativePickResolvers[reqId];
      if (fn) {{
        delete app.nativePickResolvers[reqId];
        fn(payload);
      }}
    }};

    function nativePickPath(kind) {{
      return new Promise((resolve) => {{
        const reqId = 'p_' + Math.random().toString(36).slice(2);
        app.nativePickResolvers[reqId] = resolve;
        NATIVE_BRIDGE.postMessage({{ type: 'pickPath', reqId, kind }});
      }});
    }}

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

    const STEP_TITLES = {{
      1: '第 1 步 · 选择模式',
      2: '第 2 步 · 环境与备份',
      3: '第 3 步 · 系统与空间',
      4: '第 4 步 · 确认并执行',
    }};

    function goStep(n) {{
      app.step = n;
      for (let i = 1; i <= 4; i++) {{
        $(`step-${{i}}`).classList.toggle('hidden', i !== n);
        const chip = document.querySelector(`.step-chip[data-step="${{i}}"]`);
        chip.classList.toggle('active', i === n);
        chip.classList.toggle('done', i < n);
        chip.querySelector('.step-num').textContent = i < n ? '✓' : String(i);
      }}
      $('toolbar-title').textContent = STEP_TITLES[n];
      $('btn-prev').classList.toggle('hidden', n === 1);
      $('btn-next').classList.toggle('hidden', n === 4);
      $('btn-next').textContent = n === 3 ? '核对清单' : '继续';

      if (n === 2) refreshStep2Visibility();
      if (n === 3) refreshStep3Visibility();
      if (n === 4) renderReview();
      document.querySelector('.scroll-body').scrollTo({{ top: 0, behavior: 'smooth' }});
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
        tablet_installer: ['确认平板触控安装器配置', '系统组合与空间比例会在平板 3K 屏幕上直观触控选择，这里仅需核对写入预览。'],
        pc_install: ['选择系统组合与空间比例', '自由调整 Android / Linux / 共享盘与 macOS 容量，容量条实时预览。'],
        update_macos: ['选择无损推送方式', '推荐使用局域网 SSH 免插线更新，旧版会自动保留可回滚。'],
        restore_android: ['确认还原原厂范围', '恢复引导与分区表后会自动逐字节校验，确保完好无损。'],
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
        legs.push(`<span class="legend-item"><span class="swatch" style="background:${{color}}"></span>${{label}} <b>${{gib}} GiB</b> (${{pct}}%)</span>`);
      }};
      addSeg('seg-android', 'Android', preview.android_gib, preview.pct.android, '#34c759');
      addSeg('seg-linux', 'Linux', preview.linux_gib, preview.pct.linux, '#af52de');
      addSeg('seg-shared', '共享盘', preview.shared_gib, preview.pct.shared, '#ff9500');
      addSeg('seg-macos', 'macOS', preview.macos_gib, preview.pct.macos, '#007aff');
      $('storage-bar').innerHTML = segs.join('');
      $('storage-legend').innerHTML = legs.join('');
    }}

    function applyRatioPreset(kind) {{
      document.querySelectorAll('[data-ratio]').forEach((b) => b.classList.toggle('active', b.dataset.ratio === kind));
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

    function escapeHtml(s) {{
      return String(s).replace(/[&<>"']/g, (c) => ({{ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }}[c]));
    }}

    function renderReview() {{
      const cfg = collectConfig();
      const modeNames = {{
        tablet_installer: '平板 3K 触控安装器（6 秒刷入）',
        pc_install: '电脑端离线组装与直刷',
        update_macos: '无损更新 macOS（免 9008）',
        restore_android: '1 分钟还原原厂安卓',
      }};
      const items = [
        ['执行模式', modeNames[cfg.mode] || cfg.mode],
        ['绿锁签名密钥', cfg.unlocked_bl ? '已解锁 Bootloader' : '内置公开 AOSP 密钥（免下载）'],
      ];
      if (cfg.mode !== 'update_macos') {{
        items.push(['目标槽位', cfg.slot.toUpperCase() + ' 槽']);
        items.push(['原厂引导备份', cfg.stock_boot || '（请返回第 2 步选取或一键备份）']);
      }}
      if (cfg.mode === 'pc_install') {{
        const pMap = {{ 'android-macos': 'Android + macOS 双系统', 'android-linux-macos': 'Android + Linux + macOS 三系统', 'macos-only': '纯单系统 macOS' }};
        items.push(['系统组合', pMap[cfg.preset] || cfg.preset]);
        if (cfg.preset !== 'macos-only') {{
          const extra = cfg.preset === 'android-linux-macos' ? ` / Linux ${{cfg.linux_gib}}G` : '';
          const sh = cfg.shared_gib > 0 ? ` / 共享 ${{cfg.shared_gib}}G` : '';
          items.push(['自定义空间', `Android ${{cfg.android_gib}}G${{extra}}${{sh}} / 其余给 macOS`]);
        }}
        items.push(['固件目录', cfg.fw_dir || '（请返回第 3 步选取）']);
      }} else if (cfg.mode === 'update_macos') {{
        items.push(['推送通道', cfg.ota_channel === 'ssh' ? `局域网 SSH (${{cfg.ssh_host}})` : cfg.ota_channel]);
      }} else if (cfg.mode === 'restore_android') {{
        items.push(['恢复分区表', cfg.restore_gpt ? '是（空间还给安卓）' : '否（仅还原引导）']);
      }}
      $('review-kv').innerHTML = items.map(([k, v]) => `<div class="kv-card"><div class="k">${{k}}</div><div class="v selectable">${{escapeHtml(v)}}</div></div>`).join('');
    }}

    async function refreshEdl() {{
      try {{
        const edl = await apiGet('/api/edl');
        app.edl = edl;
        const pill = $('pill-edl');
        pill.className = 'status-pill ' + (edl.connected ? 'ok' : 'warn');
        pill.innerHTML = `<span class="dot"></span> ${{edl.connected ? '已连上' : '待接入'}}`;
        $('env-edl').textContent = edl.connected ? `已连接（${{edl.details || '05c6:9008'}}）` : '未连接（进入 9008 后自动识别）';
        $('env-edl').style.color = edl.connected ? 'var(--green)' : 'var(--text-2)';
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
        if (!lines.length) lines.push('请先选取至少一个备份文件后再体检。');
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
            banner.innerHTML = `<strong>执行完成</strong><br>${{escapeHtml(data.summary || '全部步骤已通过校验。')}}`;
            if (data.out_dir) {{
              app.lastOutDir = data.out_dir;
              $('btn-open-out').classList.remove('hidden');
            }}
            await reloadBootstrapQuiet();
          }} else if (data.status === 'cancelled') {{
            banner.classList.add('warn');
            banner.textContent = '任务已手动中止，已生成的中间文件会安全保留。';
          }} else {{
            banner.classList.add('danger');
            banner.innerHTML = `<strong>执行未完成</strong><br>${{escapeHtml(data.error || '请展开下方日志查看详情。')}}`;
          }}
        }}
      }} catch (_e) {{}}
    }}

    function openConfirmDialog(action) {{
      app.pendingAction = action;
      document.querySelectorAll('.confirm-chk').forEach((c) => {{ c.checked = false; }});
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
      $('sidebar-ver').textContent = `TB322FC · ${{data.release_tag}}`;
      $('host-summary').textContent = `${{env.os}} (${{env.arch}})`;
      $('env-os').textContent = `${{env.os}} (${{env.arch}})${{env.is_wsl ? ' [WSL2]' : ''}}`;
      $('env-mirror').textContent = data.mirror_label;

      const keyPill = $('pill-key');
      if (data.bundled_key && data.bundled_key.sha1_ok) {{
        keyPill.className = 'status-pill ok';
        keyPill.innerHTML = '<span class="dot"></span> 已内置';
        $('env-key').textContent = `已内置（SHA-1 ${{data.bundled_key.sha1_prefix}}…）`;
        $('env-key').style.color = 'var(--green)';
      }} else {{
        keyPill.className = 'status-pill warn';
        keyPill.innerHTML = '<span class="dot"></span> 自动获取';
        $('env-key').textContent = '执行时自动获取并验签';
        $('env-key').style.color = 'var(--orange)';
      }}

      $('win-note').classList.toggle('hidden', env.supported_host);
      $('btn-open-out').textContent = env.os === 'Darwin' ? '在访达中显示' : '打开输出目录';

      const missing = [].concat(env.missing_flash || [], env.missing_pack || []);
      const mBox = $('env-missing-box');
      if (missing.length) {{
        mBox.classList.remove('hidden');
        mBox.innerHTML = `<strong>本机缺少工具：${{escapeHtml(missing.join(', '))}}</strong><br>安装建议：<code>${{escapeHtml(env.install_hint)}}</code>`;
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

    // Native macOS window drag / double-click zoom on titlebar
    if (NATIVE_BRIDGE) {{
      document.querySelectorAll('[data-drag-region]').forEach((el) => {{
        el.addEventListener('mousedown', (ev) => {{
          if (ev.button === 0 && !ev.target.closest('button, input, select')) {{
            NATIVE_BRIDGE.postMessage({{ type: 'startDrag' }});
          }}
        }});
        el.addEventListener('dblclick', (ev) => {{
          if (!ev.target.closest('button, input, select')) {{
            NATIVE_BRIDGE.postMessage({{ type: 'zoomWindow' }});
          }}
        }});
      }});
    }}

    // Navigation
    document.querySelectorAll('.step-chip').forEach((btn) => {{
      btn.addEventListener('click', () => goStep(parseInt(btn.dataset.step, 10)));
    }});
    $('btn-prev').addEventListener('click', () => {{ if (app.step > 1) goStep(app.step - 1); }});
    $('btn-next').addEventListener('click', () => {{ if (app.step < 4) goStep(app.step + 1); }});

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

    $('btn-refresh-edl').addEventListener('click', refreshEdl);
    $('btn-inspect-files').addEventListener('click', inspectSelectedFiles);

    // Native file/folder pickers (uses real macOS NSOpenPanel sheet inside EldenWizard.app!)
    document.querySelectorAll('[data-pick]').forEach((btn) => {{
      btn.addEventListener('click', async () => {{
        const targetId = btn.dataset.pick;
        const kind = btn.dataset.kind;
        btn.disabled = true;
        try {{
          const res = NATIVE_BRIDGE ? await nativePickPath(kind) : await apiPost('/api/pick-path', {{ kind }});
          if (res && res.path) {{
            $(targetId).value = res.path;
            if (['inp-gpt0', 'inp-stock-boot', 'inp-fw-dir'].includes(targetId)) {{
              inspectSelectedFiles();
            }}
          }} else if (res && res.unsupported) {{
            alert('当前系统未检测到图形文件弹窗，请直接把路径粘贴到输入框中。');
          }}
        }} catch (err) {{
          alert('选取路径失败：' + err.message);
        }} finally {{
          btn.disabled = false;
        }}
      }});
    }});

    $('btn-backup-dry').addEventListener('click', () => {{ goStep(4); startJob('backup_9008', {{ dry_run: true }}); }});
    $('btn-backup-run').addEventListener('click', () => {{ goStep(4); startJob('backup_9008', {{ dry_run: false }}); }});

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
      if (app.activeJobId) await apiPost('/api/job/cancel', {{ job_id: app.activeJobId }}).catch(() => {{}});
    }});

    $('btn-open-out').addEventListener('click', async () => {{
      if (!app.lastOutDir) return;
      if (NATIVE_BRIDGE) {{
        NATIVE_BRIDGE.postMessage({{ type: 'openFolder', path: app.lastOutDir }});
      }} else {{
        await apiPost('/api/open-folder', {{ path: app.lastOutDir }}).catch(() => {{}});
      }}
    }});

    // Mirror sheet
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
      $('probe-status').textContent = '测速中…';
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
          $('probe-status').textContent = `最快源：${{res.fastest}}（点保存生效）`;
        }} else {{
          $('probe-status').textContent = '均未连通，请改用本地代理或离线模式';
        }}
      }} catch (err) {{
        $('probe-status').textContent = '测速出错：' + err.message;
      }} finally {{
        $('btn-probe-mirrors').disabled = false;
      }}
    }});

    // Toolbox sheet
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
