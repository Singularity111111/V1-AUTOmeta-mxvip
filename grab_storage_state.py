# -*- coding: utf-8 -*-
"""
grab_storage_state.py

启动一个带界面的浏览器让你登录（含谷歌验证码），按 Enter 后将登录态保存到 storage_state.json。
"""

import asyncio
from playwright.async_api import async_playwright

URL = "https://newplatform.mygamevnl.com/#/DailyChanneStatistics"
OUT = "storage_state.json"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        await page.goto(URL)
        print("请在弹出的浏览器里登录并通过验证码，然后回到此窗口按 Enter ...")
        input()
        await context.storage_state(path=OUT)
        print(f"已保存登录状态到 {OUT}")
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
