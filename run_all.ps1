$python="C:\Users\User\AppData\Local\Programs\Python\Python313\python.exe"
$script=".\scripts\main.py"
$config=".\config.json"
& $python $script --config $config --tasks ops,first_recharge_recharge,first_recharge_return,gift_type,promotion,daily_channel,ltv
Pause
