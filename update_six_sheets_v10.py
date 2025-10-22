# -*- coding: utf-8 -*-
"""
update_six_sheets_v10.py

融合你的 V10 逻辑（标准化日期、DataFrame 比对更新）与 6 个目标数据 Sheet：
- 每日渠道统计
- 渠道首充复登
- 渠道首充复充
- 短信ltv
- 网红ltv
- 投放ltv

特性：
- 从 ./ready/*.csv 读取并合并（也兼容项目根目录 *.csv）；
- 主键(平台, 日期, [渠道]) 覆盖更新；
- LTV Sheet 自动按渠道关键字（短信/网红/投放）分桶；
- 仅更新数据 Sheet，不触碰红色公式 Sheet；
- 与你的 CSV→Excel 更新风格保持一致（保留 DataFrame.update + 追加新行）。
"""

import os, glob, re, shutil
from pathlib import Path
from datetime import datetime
import pandas as pd
import openpyxl
from openpyxl.utils.dataframe import dataframe_to_rows

READY_DIR = Path("ready")

# ======= 关键字分类（可自行扩充） =======
SMS_KEYS   = ["短信", "SMS", "sms"]
INFL_KEYS  = ["网红", "达人", "influencer", "kol", "KOL"]
ADS_KEYS   = ["投放", "广告", "ads", "ad", "信息流", "推广"]

def classify_channel(ch: str) -> str:
    s = str(ch or "").lower()
    def has_any(keys): 
        return any(k.lower() in s for k in keys)
    if has_any(SMS_KEYS):  return "短信ltv"
    if has_any(INFL_KEYS): return "网红ltv"
    if has_any(ADS_KEYS):  return "投放ltv"
    return "投放ltv"

def to_standard_date(series):
    return pd.to_datetime(series, errors='coerce').dt.strftime('%Y-%m-%d')

def normalize_columns(df: pd.DataFrame):
    cols_map = {}
    for c in df.columns:
        lc = str(c).strip().lower()
        if lc in ("platform","平台","plat","平台名称","游戏"): cols_map[c] = "平台"
        elif lc in ("date","日期","day","时间","统计日期"):   cols_map[c] = "日期"
        elif lc in ("channel","渠道","分组","渠道名称"):       cols_map[c] = "渠道"
    return df.rename(columns=cols_map)

def load_csvs() -> pd.DataFrame:
    parts = []
    files = []
    files += sorted(READY_DIR.glob("*.csv"))
    files += [Path(p) for p in glob.glob("*.csv")]
    seen = set()
    for fp in files:
        if fp.name in seen: continue
        seen.add(fp.name)
        try:
            df = pd.read_csv(fp, keep_default_na=False, dtype=str, encoding="utf-8")
        except UnicodeDecodeError:
            df = pd.read_csv(fp, keep_default_na=False, dtype=str, encoding="gbk", errors="ignore")
        df["__source_file"] = fp.name
        parts.append(df)
    if not parts:
        return pd.DataFrame()
    big = pd.concat(parts, ignore_index=True)
    big = normalize_columns(big)
    if "日期" in big.columns:
        big["日期"] = pd.to_datetime(big["日期"], errors="coerce")
    return big

def upsert_by_keys(target_df: pd.DataFrame, source_df: pd.DataFrame, keys: list) -> pd.DataFrame:
    if target_df is None or target_df.empty:
        return source_df.copy()
    t = target_df.copy()
    s = source_df.copy()

    for k in keys:
        if k in t.columns and k in s.columns:
            if k == "日期":
                t[k] = pd.to_datetime(t[k], errors="coerce")
                s[k] = pd.to_datetime(s[k], errors="coerce")
            else:
                t[k] = t[k].astype(str)
                s[k] = s[k].astype(str)

    # 对齐列
    for c in s.columns:
        if c not in t.columns: t[c] = pd.NA
    for c in t.columns:
        if c not in s.columns: s[c] = pd.NA
    t = t[s.columns]

    # 使用 multi-index 进行 update + append
    t_idx = t.set_index(keys)
    s_idx = s.set_index(keys)

    # update
    t_idx.update(s_idx)

    # append new rows
    new_idx = s_idx.loc[~s_idx.index.isin(t_idx.index)]
    merged = pd.concat([t_idx, new_idx], axis=0)
    merged = merged.reset_index()
    return merged

def smart_update_six_sheets(in_xlsx: str, out_xlsx: str):
    # 准备输出副本
    try:
        shutil.copy(in_xlsx, out_xlsx)
        print(f"✓ 已创建安全副本: {out_xlsx}")
    except Exception as e:
        print(f"[错误] 创建副本失败: {e}")
        return

    # 载入所有 CSV
    all_df = load_csvs()
    if all_df.empty:
        print("ready/ 下没有 CSV，结束。")
        return

    # 额外构造 LTV 三类
    ltv_df = all_df.copy()
    if "渠道" not in ltv_df.columns:
        ltv_df["渠道"] = ""
    ltv_df["__ltv_sheet"] = ltv_df["渠道"].map(classify_channel)

    plan = [
        ("每日渠道统计", ["平台","日期","渠道"], all_df),
        ("渠道首充复登", ["平台","日期","渠道"], all_df),
        ("渠道首充复充", ["平台","日期","渠道"], all_df),
        ("短信ltv",     ["平台","日期","渠道"], ltv_df[ltv_df["__ltv_sheet"]=="短信ltv"].drop(columns="__ltv_sheet", errors="ignore")),
        ("网红ltv",     ["平台","日期","渠道"], ltv_df[ltv_df["__ltv_sheet"]=="网红ltv"].drop(columns="__ltv_sheet", errors="ignore")),
        ("投放ltv",     ["平台","日期","渠道"], ltv_df[ltv_df["__ltv_sheet"]=="投放ltv"].drop(columns="__ltv_sheet", errors="ignore")),
    ]

    try:
        wb = openpyxl.load_workbook(out_xlsx)
    except Exception as e:
        print(f"[错误] 打开 Excel 失败: {e}")
        return

    for sheet_name, keys, incoming in plan:
        if incoming is None or incoming.empty:
            print(f"- {sheet_name}: 无数据，跳过。")
            continue

        if sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
        else:
            ws = wb.create_sheet(title=sheet_name)

        rows = list(ws.iter_rows(values_only=True))
        if rows:
            header = [str(c).strip() if c is not None else '' for c in rows[0]]
            if len(rows) > 1:
                target_df = pd.DataFrame(rows[1:], columns=header)
            else:
                target_df = pd.DataFrame(columns=header)
        else:
            # 若 sheet 为空，直接使用 incoming 列作为表头
            target_df = pd.DataFrame(columns=list(incoming.columns))

        # 列对齐
        incoming = incoming.copy()
        incoming = incoming[[c for c in incoming.columns]]  # 保持原列顺序
        for c in target_df.columns:
            if c not in incoming.columns:
                incoming[c] = pd.NA
        for c in incoming.columns:
            if c not in target_df.columns:
                target_df[c] = pd.NA
        incoming = incoming[target_df.columns]

        # upsert
        merged = upsert_by_keys(target_df, incoming, keys)

        # 写回
        ws.delete_rows(1, ws.max_row)
        ws.append(list(merged.columns))
        for _, row in merged.iterrows():
            ws.append([row.get(c, None) for c in merged.columns])

        print(f"✓ {sheet_name}: 已更新（现有 {len(merged)} 行）。")

    wb.save(out_xlsx)
    print(f"\n[OK] 六个数据 Sheet 更新完成：{out_xlsx}")

if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--in",  dest="infile",  required=True, help="需要覆盖的文件.xlsx（原模板）")
    ap.add_argument("--out", dest="outfile", required=True, help="输出文件.xlsx（不会修改原文件）")
    args = ap.parse_args()
    smart_update_six_sheets(args.infile, args.outfile)
