@echo off
set "PYTHON=C:\Users\User\AppData\Local\Programs\Python\Python313\python.exe"
set "SCRIPT=scripts\main.py"
set "CONFIG=config.json"
"%PYTHON%" "%SCRIPT%" --config "%CONFIG%" --tasks ops,first_recharge_recharge,first_recharge_return,gift_type,promotion,daily_channel,ltv
pause
