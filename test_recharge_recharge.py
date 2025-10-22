#!/usr/bin/env python
# -*- coding: utf-8 -*-
import asyncio
import subprocess
import sys

def test_recharge_recharge():
    """测试 first_recharge_recharge 任务"""
    try:
        # 设置环境变量
        env = {
            'PYTHONIOENCODING': 'utf-8',
            'PYTHONUTF8': '1'
        }
        
        # 运行任务
        result = subprocess.run([
            sys.executable, 
            'scripts/main.py', 
            '--tasks', 'first_recharge_recharge'
        ], 
        env=env,
        capture_output=True, 
        text=True,
        encoding='utf-8'
        )
        
        print("STDOUT:")
        print(result.stdout)
        print("\nSTDERR:")
        print(result.stderr)
        print(f"\nReturn code: {result.returncode}")
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_recharge_recharge()
