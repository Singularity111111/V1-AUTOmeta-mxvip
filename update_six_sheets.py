# -*- coding: utf-8 -*-
"""
update_six_sheets.py

将 ready/ 下导出的 CSV 数据合并入 Excel 模板六个数据 Sheet：
- 每日渠道统计
- 渠道首充复登
- 渠道首充复充
- 短信ltv
- 网红ltv
- 投放ltv

规则：
- 仅更新数据 Sheet，不修改红色公式 Sheet；
- 键（平台, 日期[, 渠道]）对比，存在则覆盖，不存在则追加；
- LTV Sheet 的分桶（短信/网红/投放）按“渠道名关键字”自动分类；
- 所有路径相对，Windows 可直接运行。

用法：
python update_six_sheets.py --in 需要覆盖的文件.xlsx --out 需要覆盖的文件_updated_final.xlsx
"""

import argparse, os, re
from pathlib import Path
import pandas as pd
from openpyxl import load_workbook
from datetime import datetime

READY_DIR = Path("ready")

# ---- 关键字分类：可按需扩充 ----
SMS_KEYS   = ["短信", "SMS", "sms"]
INFL_KEYS  = ["网红", "达人", "influencer", "kol", "KOL"]
ADS_KEYS   = ["投放", "广告", "ads", "ad", "投放ltv"]

def classify_channel(ch: str) -> str:
    s = str(ch or "").lower()
    def has_any(keys): 
        return any(k.lower() in s for k in keys)
    if has_any(SMS_KEYS):  return "短信ltv"
    if has_any(INFL_KEYS): return "网红ltv"
    if has_any(ADS_KEYS):  return "投放ltv"
    # 默认归入“投放ltv”，避免漏网
    return "投放ltv"

def _to_date(v):
    if pd.isna(v): return None
    if isinstance(v, (pd.Timestamp,)): 
        return v.date()
    if isinstance(v, str):
        v=v.strip().replace("/", "-")
        for fmt in ("%Y-%m-%d","%Y-%m-%d %H:%M:%S","%Y/%m/%d","%Y%m%d"):
            try: return datetime.strptime(v, fmt).date()
            except: pass
    if isinstance(v, (int, float)) and not pd.isna(v):
        try:
            return pd.to_datetime(v, unit="D", origin="1899-12-30").date()  # Excel serial
        except: pass
    try:
        return pd.to_datetime(v).date()
    except: 
        return None

def normalize_columns(df: pd.DataFrame):
    # 标准列名：平台、日期、渠道（可选），其它指标保持不变
    cols = {c: c for c in df.columns}
    for c in df.columns:
        lc = str(c).lower().strip()
        if lc in ("platform","平台","plat","游戏","平台名称"): cols[c] = "平台"
        elif lc in ("date","日期","day","时间","统计日期"):   cols[c] = "日期"
        elif lc in ("channel","渠道","分组","渠道名称"):       cols[c] = "渠道"
    df = df.rename(columns=cols)
    if "日期" in df.columns:
        df["日期"] = df["日期"].map(_to_date)
    return df

def read_ready_csvs() -> pd.DataFrame:
    # 合并 ready/ 下所有 CSV，为避免冲突，保留原列名，随后标准化关键列
    files = sorted(READY_DIR.glob("*.csv"))
    parts = []
    for fp in files:
        try:
            df = pd.read_csv(fp, encoding="utf-8")
        except UnicodeDecodeError:
            df = pd.read_csv(fp, encoding="gbk", errors="ignore")
        df["__source_file"] = fp.name
        parts.append(df)
    if not parts:
        return pd.DataFrame()
    big = pd.concat(parts, ignore_index=True)
    big = normalize_columns(big)
    return big

def upsert(target: pd.DataFrame, incoming: pd.DataFrame, keys: list) -> pd.DataFrame:
    if target is None or target.empty:
        return incoming.copy()
    # 把键列都转为字符串/日期统一
    t = target.copy()
    inc = incoming.copy()
    if "日期" in t.columns:   t["日期"] = t["日期"].map(_to_date)
    if "日期" in inc.columns: inc["日期"] = inc["日期"].map(_to_date)

    # 去重：incoming 按键保留最后一条
    inc = inc.sort_values(by=["日期"] if "日期" in inc.columns else []).drop_duplicates(subset=keys, keep="last")

    # 先去掉 target 中键冲突的，再追加
    if set(keys).issubset(t.columns):
        # 对齐列
        for c in inc.columns:
            if c not in t.columns:
                t[c] = pd.NA
        for c in t.columns:
            if c not in inc.columns:
                inc[c] = pd.NA
        t = t[inc.columns]
        mask = None
        for i,k in enumerate(keys):
            m = t[k].astype(str) == inc[k].astype(str)
            mask = m if i==0 else (mask & m)
        t = t[~mask]
        merged = pd.concat([t, inc], ignore_index=True)
        return merged
    else:
        # 键列不全，直接附加
        merged = pd.concat([t, inc], ignore_index=True)
        return merged

def update_workbook(in_xlsx: Path, out_xlsx: Path):
    # 读取模板
    wb = load_workbook(in_xlsx)
    # 读 ready/
    data = read_ready_csvs()
    if data.empty:
        print("ready/ 下没有可用 CSV，跳过更新。")
        wb.save(out_xlsx)
        return

    data = normalize_columns(data)

    # 拆分 LTV 三类
    ltv_df = data.copy()
    if "渠道" not in ltv_df.columns:
        ltv_df["渠道"] = ""
    ltv_df["__ltv_sheet"] = ltv_df["渠道"].map(classify_channel)

    # Sheet 映射与主键
    plan = [
        ("每日渠道统计", ["平台","日期","渠道"]),
        ("渠道首充复登", ["平台","日期","渠道"]),
        ("渠道首充复充", ["平台","日期","渠道"]),
        ("短信ltv",     ["平台","日期","渠道"]),
        ("网红ltv",     ["平台","日期","渠道"]),
        ("投放ltv",     ["平台","日期","渠道"]),
    ]

    for sheet_name, keys in plan:
        if sheet_name not in wb.sheetnames:
            print(f"[WARN] 模板中不存在工作表：{sheet_name}，已跳过。")
            continue

        # 根据 sheet 取对应数据子集
        if sheet_name in ("短信ltv","网红ltv","投放ltv"):
            sub = ltv_df[ltv_df["__ltv_sheet"] == sheet_name].drop(columns=["__ltv_sheet"], errors="ignore")
        else:
            # 简单策略：按文件名或列特征过滤（如需更严格可加自定义规则）
            sub = data.copy()

        # 读出该 sheet 为 DataFrame
        ws = wb[sheet_name]
        existing = pd.DataFrame(ws.values)
        if existing.empty or existing.shape[0] == 0:
            headers = list(sub.columns)
            existing = pd.DataFrame(columns=headers)
        else:
            # 第一行做表头
            headers = existing.iloc[0].tolist()
            existing = existing.iloc[1:]
            existing.columns = headers

        # 统一列
        sub = normalize_columns(sub)
        for c in existing.columns:
            if c not in sub.columns:
                sub[c] = pd.NA
        for c in sub.columns:
            if c not in existing.columns:
                existing[c] = pd.NA
        sub = sub[existing.columns]

        # 按主键 upsert
        incoming = sub.dropna(subset=[k for k in keys if k in sub.columns], how="all")
        merged = upsert(existing, incoming, keys)

        # 回写
        # 清空 sheet 并写表头+数据
        ws.delete_rows(1, ws.max_row)
        ws.append(list(merged.columns))
        for _, row in merged.iterrows():
            ws.append([row.get(c, None) for c in merged.columns])

    wb.save(out_xlsx)
    print(f"[OK] 已更新：{out_xlsx}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in",  dest="infile",  required=True, help="需要覆盖的文件.xlsx（原模板）")
    ap.add_argument("--out", dest="outfile", required=True, help="输出文件.xlsx（不会修改原文件）")
    args = ap.parse_args()
    update_workbook(Path(args.infile), Path(args.outfile))

if __name__ == "__main__":
    main()
