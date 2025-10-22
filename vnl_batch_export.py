# -*- coding: utf-8 -*-
"""
vnl_batch_export.py  (patched for 'daily' 次日 & 3 exports)

改动要点：
- 修复正则 "bad character range"：normalize_text_for_match 的字符类已正确转义。
- 更稳的选择器等待：在点击 .el-select 前使用 wait_for_selector，可回退到暂停人工确认。
- “每日渠道统计”专用逻辑：
  1) 先设置日期后，优先点击页面上的“次日/次日数据/含次日”开关；
  2) 若找不到开关，则自动把开始/结束日期都 +1 天（以 end 为准）；
  3) 点击查询后，自动识别当前页面**三个导出模块**并逐一导出，保存为 _mod1/_mod2/_mod3 后缀。
- 截图函数在页面关闭时不再抛异常。
"""

import asyncio, argparse, re, os, datetime as dt, pathlib, sys, json
from typing import Optional, List, Tuple
from playwright.async_api import async_playwright, TimeoutError as PWTimeout

# =============================== 配置区 ==================================
DEFAULT_START_DATE = "2025-09-01"
DEFAULT_END_DATE   = "2025-10-08"
DEFAULT_REPORTS    = ["daily", "rfd", "rfc", "ltv"]

DEFAULT_PLATFORMS = [
    "1102 | TL_333_XXX_AAA_DP",
]

DEFAULT_CHANNELS = [
    # "0 / 全部渠道",
]

BASE_ORIGIN = "https://newplatform.mygamevnl.com"
REPORT_PATHS = {
    "daily": "/#/DailyChanneStatistics",
    "rfd":   "/#/DailyChanneStatistics",
    "rfc":   "/#/DailyChanneStatistics",
    "ltv":   "/#/DailyChanneStatistics",
}
# =======================================================================

USER_DATA_DIR  = "pw-user-data-vnl"
OUTDIR   = pathlib.Path("ready")
SHOTDIR  = pathlib.Path("shots")
STATE_FN = pathlib.Path("storage_state.json")

SLICE_DAYS     = 30
MAX_RETRY      = 2
SLOWMO         = 50
EXPORT_TEXT_RX = re.compile(r"(导出本页数据|导出|下载|Export|Download)", re.I)

INVALID_FS_CHARS = re.compile(r'[<>:"/\\|?*]+')

def sanitize_filename(name: str) -> str:
    name = INVALID_FS_CHARS.sub('_', name)
    name = re.sub(r'\s+', ' ', name).strip()
    return name

def normalize_text_for_match(s: str) -> str:
    s = s or ''
    # 修复：连字符必须转义或放末尾
    s = re.sub(r'[\\/\-\|\s]+', '', s)
    return s.lower()

def date_chunks(start: dt.date, end: dt.date, size: int):
    cur = start
    while cur <= end:
        nxt = min(cur + dt.timedelta(days=size-1), end)
        yield cur, nxt
        cur = nxt + dt.timedelta(days=1)

async def ensure_dirs():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    SHOTDIR.mkdir(parents=True, exist_ok=True)

async def snapshot(page, name: str):
    try:
        p = SHOTDIR / f"{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}_{name}.png"
        await page.screenshot(path=str(p), full_page=True)
        print(f"[SHOT] {p.name}")
    except Exception:
        print("[SHOT] 页面已关闭，无法截图。")

async def wait_login_pause(page):
    try:
        # 若有登录元素，暂停人工通过验证码
        candidates = [
            "input[type=password]",
            "iframe[src*='recaptcha']",
            "button:has-text('登录')",
            "button:has-text('Sign in')",
        ]
        for sel in candidates:
            if await page.locator(sel).count():
                print("[PAUSE] 检测到登录/验证码界面，请处理后按 ▶ 继续。")
                await snapshot(page, "login_pause")
                await page.pause()
                break
    except Exception:
        pass

async def wait_for_selects(page, min_count=1, timeout=30000) -> bool:
    try:
        await page.wait_for_selector(".el-select", state="visible", timeout=timeout)
        if await page.locator(".el-select").count() >= min_count:
            return True
    except PWTimeout:
        pass
    print("[WARN] 未检测到 .el-select，已截图并暂停以便你手动点一次。")
    await snapshot(page, "no_el_select")
    await page.pause()
    return False

async def set_daterange(page, start: str, end: str) -> bool:
    # 先尝试 Element Plus 范围选择器
    rng = page.locator(".el-range-input")
    if await rng.count() >= 2:
        s = rng.nth(0); e = rng.nth(1)
        await s.click(); await s.fill(start); await s.press("Enter")
        await e.click(); await e.fill(end);   await e.press("Enter")
        return True
    # 兜底：两个单独 placeholder
    s = page.locator("input[placeholder*='开始'], input[placeholder*='Start']")
    e = page.locator("input[placeholder*='结束'], input[placeholder*='End']")
    if await s.count() and await e.count():
        await s.first.fill(start); await e.first.fill(end)
        try:
            await e.first.press("Enter")
        except Exception:
            pass
        return True
    print("[WARN] 未找到日期输入，已截屏并暂停。")
    await snapshot(page, "no_date_inputs")
    await page.pause()
    return False

async def try_toggle_next_day(page) -> bool:
    """尝试点击 '次日' 相关的 tab/开关；找不到返回 False。"""
    labels = ["次日", "次日数据", "含次日", "Next Day"]
    for txt in labels:
        btn = page.get_by_role("button", name=re.compile(txt))
        if await btn.count():
            try:
                await btn.first.click()
                await page.wait_for_timeout(300)
                print("[DAILY] 已点击次日按钮。")
                return True
            except Exception:
                pass
        # 也尝试 switch/checkbox
        sw = page.locator("label,span,div").filter(has_text=re.compile(txt))
        if await sw.count():
            try:
                await sw.first.click()
                await page.wait_for_timeout(300)
                print("[DAILY] 已切换次日开关。")
                return True
            except Exception:
                pass
    return False

def plus_one_day(yyyy_mm_dd: str) -> str:
    d = dt.datetime.strptime(yyyy_mm_dd, "%Y-%m-%d").date()
    return (d + dt.timedelta(days=1)).strftime("%Y-%m-%d")

async def click_query_if_exists(page):
    for txt in ["查询","搜索","Search","查询数据","筛选"]:
        btn = page.get_by_role("button", name=re.compile(txt))
        if await btn.count():
            await btn.first.click()
            await page.wait_for_timeout(600)
            return True
    return False

async def click_export_and_capture(page, basename: str) -> bool:
    btn = page.get_by_role("button", name=EXPORT_TEXT_RX)
    if not await btn.count():
        btn = page.locator("button, .el-button").filter(has_text=EXPORT_TEXT_RX)
    if not await btn.count():
        print("[PAUSE] 找不到导出按钮，已截屏。请手点一次再 Resume。")
        await snapshot(page, "no_export_btn")
        await page.pause()

    # 标准下载
    try:
        async with page.expect_download(timeout=45000) as dl_info:
            await btn.first.click()
        dl = await dl_info.value
        from pathlib import Path
        out = Path("ready") / basename
        await dl.save_as(out)
        print(f"[DL] {basename}")
        return True
    except Exception as e:
        print(f"[INFO] expect_download 未命中：{e}")

    # 弹窗下载
    try:
        async with page.context.expect_page() as popup_info:
            await btn.first.click()
        popup = await popup_info.value
        try:
            async with popup.expect_download(timeout=45000) as dl_info:
                pass
            dl = await dl_info.value
            from pathlib import Path
            out = Path("ready") / basename
            await dl.save_as(out)
            print(f"[DL-Popup] {basename}")
            await popup.close()
            return True
        except Exception:
            await popup.wait_for_load_state("networkidle")
            await snapshot(popup, "popup_loaded")
            await popup.close()
    except Exception as e:
        print(f"[INFO] 未检测到弹出页：{e}")

    # XHR 响应提示
    hit = {"ok": False}
    def _on_response(resp):
        try:
            cd = resp.headers.get("content-disposition") or ""
            if "attachment" in cd.lower():
                hit["ok"] = True
        except Exception:
            pass
    page.on("response", _on_response)
    try:
        await btn.first.click()
        await page.wait_for_timeout(3000)
        if hit["ok"]:
            print("[HINT] 可能为 XHR Blob 下载（Playwright 不易捕获）。")
            await snapshot(page, "xhr_blob_download")
            return False
    finally:
        page.remove_listener("response", _on_response)

    print("[PAUSE] 导出点击后无文件。请手动导出一次，然后 Resume。")
    await snapshot(page, "no_download_after_click")
    await page.pause()
    return False

async def click_all_exports_daily(page, baseprefix: str) -> int:
    """
    每日渠道统计页：识别三个导出模块并依次导出。
    方案：抓取当前视图内所有匹配 Export 文案的按钮，去重后逐一点击。
    """
    # 某些实现使用 <a> 或其他元素，这里用通配匹配
    candidates = page.locator("button:has-text('导出'), .el-button:has-text('导出'), button:has-text('Export'), a:has-text('导出')")
    n = await candidates.count()
    if n == 0:
        # 回退：使用通用匹配
        candidates = page.locator("button, .el-button, a").filter(has_text=EXPORT_TEXT_RX)
        n = await candidates.count()
    if n == 0:
        print("[DAILY] 页面上没有发现导出按钮。")
        return 0

    exported = 0
    # 逐一点击前 3 个可见按钮
    cap = min(3, n)
    for i in range(cap):
        btn = candidates.nth(i)
        label = f"{baseprefix}_mod{i+1}.csv"
        ok = False
        for attempt in range(MAX_RETRY + 1):
            try:
                async with page.expect_download(timeout=45000) as dl_info:
                    await btn.click()
                dl = await dl_info.value
                await dl.save_as(OUTDIR / label)
                print(f"[DL-DAILY] {label}")
                ok = True; exported += 1; break
            except Exception as e:
                print(f"[INFO] DAILY 导出尝试失败：{e}")
                await page.wait_for_timeout(800)
        if not ok:
            await snapshot(page, f"daily_export_mod{i+1}_failed")
    return exported

async def export_one(page, report: str, report_path: str, date_start: str, date_end: str,
                     platform_text: str, channel_text: Optional[str]) -> None:
    await page.goto(BASE_ORIGIN + report_path)
    await page.wait_for_load_state("networkidle")
    await wait_login_pause(page)
    await wait_for_selects(page, min_count=1, timeout=30000)

    # 选择平台
    try:
        sel = page.locator(".el-select").first
        await sel.click()
    except PWTimeout:
        await snapshot(page, "select_click_timeout")
        await page.pause()

    # 打开平台下拉并搜索
    dd  = page.locator(".el-select-dropdown:visible").last
    if not await dd.count():
        # 再次尝试点击展开
        await page.locator(".el-select").first.click()
        await page.wait_for_timeout(200)
        dd  = page.locator(".el-select-dropdown:visible").last
    if not await dd.count():
        print("[WARN] 下拉未弹出，暂停人工选择。")
        await snapshot(page, "no_dropdown")
        await page.pause()
    else:
        # 输入过滤
        try:
            inp = dd.locator("input").first
            if await inp.count():
                await inp.fill("")
                await inp.type(platform_text, delay=20)
                await page.wait_for_timeout(300)
        except Exception:
            pass
        # 直接点包含项（保留模糊匹配策略）
        items = dd.locator("li[role=option], .el-select-dropdown__item")
        target = items.filter(has_text=platform_text)
        if not await target.count():
            # 模糊匹配
            target_norm = normalize_text_for_match(platform_text)
            cnt = await items.count()
            chosen = None
            for i in range(min(cnt, 400)):
                t = await items.nth(i).inner_text()
                if normalize_text_for_match(t).find(target_norm) != -1:
                    chosen = items.nth(i); break
            if chosen:
                await chosen.click()
            else:
                print(f"[PAUSE] 未找到平台：{platform_text}，请手动选择后 Resume。")
                await snapshot(page, "platform_not_found")
                await page.pause()
        else:
            await target.first.click()

    # 渠道可选
    if channel_text:
        try:
            sel2 = page.locator(".el-select").nth(1)
            await sel2.click()
            dd2 = page.locator(".el-select-dropdown:visible").last
            if await dd2.count():
                inp2 = dd2.locator("input").first
                if await inp2.count():
                    await inp2.fill("")
                    await inp2.type(channel_text, delay=20)
                    await page.wait_for_timeout(300)
                items2 = dd2.locator("li[role=option], .el-select-dropdown__item")
                tar2 = items2.filter(has_text=channel_text)
                if await tar2.count():
                    await tar2.first.click()
                else:
                    await items2.first.click()
            else:
                await snapshot(page, "channel_dropdown_missing")
                await page.pause()
        except Exception as e:
            print(f"[WARN] 渠道选择失败：{e}")
            await snapshot(page, "channel_select_fail")

    # 日期
    await set_daterange(page, date_start, date_end)

    # 每日渠道统计的“次日”与“三导出”
    if report.lower() == "daily":
        toggled = await try_toggle_next_day(page)
        if not toggled:
            # 找不到“次日”按钮，改为日期 +1（以结束日为准）
            adj_start = plus_one_day(date_start)
            adj_end   = plus_one_day(date_end)
            await set_daterange(page, adj_start, adj_end)
            print(f"[DAILY] 未发现次日开关，已将日期改为 {adj_start} ~ {adj_end}")

    await click_query_if_exists(page)

    if report.lower() == "daily":
        baseprefix = sanitize_filename(f"{platform_text}_{channel_text or '全部渠道'}_{date_start}_{date_end}")
        cnt = await click_all_exports_daily(page, baseprefix=baseprefix)
        if cnt == 0:
            print("[DAILY] 未能导出三个模块，请手动确认页面元素。")
    else:
        # 默认导出（分片）
        s = dt.datetime.strptime(date_start, "%Y-%m-%d").date()
        e = dt.datetime.strptime(date_end,   "%Y-%m-%d").date()
        for a,b in date_chunks(s, e, SLICE_DAYS):
            raw_base = f"{platform_text}_{channel_text or '全部渠道'}_{a}_{b}.csv"
            base = sanitize_filename(raw_base)
            ok = False
            for attempt in range(MAX_RETRY + 1):
                if await click_export_and_capture(page, base):
                    ok = True; break
                await page.wait_for_timeout(1200)
            if not ok:
                print(f"[FAIL] 未拿到文件：{base}")

async def run_batch(start: str, end: str, reports: List[str], headless: Optional[bool]):
    await ensure_dirs()

    platforms = []
    if os.path.exists("platforms.txt"):
        with open("platforms.txt", "r", encoding="utf-8") as f:
            platforms = [ln.strip() for ln in f if ln.strip()]
    if not platforms:
        platforms = DEFAULT_PLATFORMS

    channels: List[Optional[str]] = [None]
    if os.path.exists("channels.txt"):
        with open("channels.txt", "r", encoding="utf-8") as f:
            cands = [ln.strip() for ln in f if ln.strip()]
            if cands:
                channels = cands
    elif DEFAULT_CHANNELS:
        channels = DEFAULT_CHANNELS

    async with async_playwright() as p:
        if STATE_FN.exists():
            browser = await p.chromium.launch(headless=headless if headless is not None else False, slow_mo=SLOWMO)
            data = json.loads(STATE_FN.read_text(encoding="utf-8"))
            ctx = await browser.new_context(storage_state=data, accept_downloads=True, viewport={"width": 1600, "height": 900})
            page = await ctx.new_page()
        else:
            browser = await p.chromium.launch_persistent_context(
                USER_DATA_DIR, headless=False if headless is None else headless,
                accept_downloads=True, slow_mo=SLOWMO, viewport={"width": 1600, "height": 900}
            )
            page = await browser.new_page()

        for report in reports:
            report_path = REPORT_PATHS.get(report.lower(), REPORT_PATHS["daily"])
            for plat in platforms:
                for ch in channels:
                    print(f"\n=== 导出：report={report}, platform={plat}, channel={ch or '全部渠道'} ===")
                    try:
                        await export_one(page, report, report_path, start, end, plat, ch)
                    except Exception as e:
                        print(f"[ERROR] 导出异常：{e}")
                        await snapshot(page, "export_exception")
        try:
            if hasattr(browser, "close"):
                await browser.close()
        except Exception:
            pass

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", help="YYYY-MM-DD（可省略，使用配置区默认）")
    ap.add_argument("--end",   help="YYYY-MM-DD（可省略，使用配置区默认）")
    ap.add_argument("--report", action="append", help="daily / rfd / rfc / ltv，可多次指定（可省略）")
    ap.add_argument("--headless", action="store_true", help="无界面运行")
    args = ap.parse_args()

    start = args.start or DEFAULT_START_DATE
    end   = args.end   or DEFAULT_END_DATE
    reports = args.report or DEFAULT_REPORTS

    print(f"[RUN] start={start}, end={end}, reports={reports}")
    asyncio.run(run_batch(start, end, reports, headless=args.headless))

if __name__ == "__main__":
    main()
