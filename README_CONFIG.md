# 爬虫配置说明

## 快速开始

### 方法一：切换到新网站（元素相同）

如果新网站的页面结构和元素与当前网站完全相同，只需要：

1. **修改 `config.json` 的 `base_origin`：**
```json
{
  "base_origin": "https://your-new-website.com",
  // ... 其他配置保持不变
}
```

2. **运行爬虫：**
```bash
python scripts/main.py --config config.json --tasks ops,ltv
```

---

### 方法二：为新网站创建独立配置文件

如果新网站的路由、菜单等也不同，建议创建新的配置文件：

1. **复制模板文件：**
```bash
copy config_template.json config_site2.json
```

2. **修改配置文件 `config_site2.json`：**

#### 必须修改的配置项：

- **`base_origin`**: 新网站的网址
  ```json
  "base_origin": "https://newsite.example.com"
  ```

- **`force_routes`** (可选): 如果知道路由哈希，可以直接跳转
  ```json
  "force_routes": {
    "ops": "#/Dashboard",
    "ltv": "#/LTV",
    "first_recharge_return": "#/UserRetention"
  }
  ```

- **`menus`**: 菜单导航路径
  ```json
  "menus": {
    "ops": ["一级菜单", "二级菜单", "运营统计"],
    "ltv": ["数据中心", "LTV分析"]
  }
  ```

- **`manual_platform_targets`**: 需要遍历的平台列表
  ```json
  "manual_platform_targets": [
    "全平台",
    "Facebook",
    "Google"
  ]
  ```

#### 可选修改的配置项：

- **`date_open_strategy`**: 日期选择器的打开策略（根据UI框架调整）
- **`buttons`**: 导出按钮的文本匹配规则
- **`selectors`**: 下拉框索引位置

3. **运行爬虫时指定配置文件：**
```bash
python scripts/main.py --config config_site2.json --tasks ops,ltv
```

---

## 配置项详解

### 1. 基本配置

| 配置项 | 说明 | 示例 |
|--------|------|------|
| `base_origin` | 网站根地址 | `"https://example.com"` |
| `frame_selector` | iframe选择器（如果页面在iframe中） | `"iframe#main"` 或 `""` |
| `selectors.platform_select_index` | 平台下拉框的索引 | `0` (第一个下拉框) |

### 2. 路由配置 (force_routes)

**作用**: 直接跳转到指定页面，跳过菜单点击，速度更快。

**如何获取路由哈希？**
1. 手动访问目标页面
2. 查看浏览器地址栏，复制 `#` 后面的部分
   - 例如：`https://example.com/#/Dashboard` → 配置为 `"#/Dashboard"`

**示例：**
```json
"force_routes": {
  "ops": "#/OpsDashboard",
  "ltv": "#/UserLTV"
}
```

**注意**: 如果不配置 `force_routes`，程序会使用 `menus` 中的菜单路径进行导航。

### 3. 菜单配置 (menus)

**作用**: 当没有配置 `force_routes` 时，通过点击菜单导航到目标页面。

**格式**: 数组，按照从上到下的顺序点击菜单。

**示例：**
```json
"menus": {
  "ops": ["数据统计", "运营统计"],
  "ltv": ["数据中心", "用户分析", "LTV"]
}
```

### 4. 平台模式 (menu_modes)

**作用**: 控制是否需要手动选择平台。

**配置项：**
```json
"menu_modes": {
  "ops": { "manual_platform": false },  // 不需要选择平台
  "ltv": { "manual_platform": true }    // 需要遍历平台列表
}
```

### 5. 平台列表配置

⚠️ **重要提示：不同网站的平台列表是不同的！**

**`manual_platform_targets`**: 需要遍历的平台列表

**旧网站示例（mygamevnl.com）：**
```json
"manual_platform_targets": [
  "全平台",
  "2 | FB",
  "12 | ORGANIC",
  "1102 | TL_333_XXX_AAA_DP",
  "1103 | TL_333_XXX_AAA_JG",
  "1104 | TL_111_KKK_BBB_A8"
]
```

**新网站示例（mygamemxvip.com）：**
```json
"manual_platform_targets": [
  "全平台",
  "1145 | A8_111_KKK_BBB_YT",
  "1146 | A8_111_KKK_BBB_DUDU",
  "1147 | A8_111_KKK_BBB_R1",
  "1148 | A8_111_KKK_BBB_GZ"
]
```

**注意事项：**
- 平台名称必须与网站下拉框中的文本**完全匹配**（包括空格、大小写、特殊字符）
- 建议直接复制粘贴网站上的文本
- "全平台" 通常保留在第一位

**`skip_platform_targets`**: 需要跳过的平台（可选）
```json
"skip_platform_targets": [
  "2 | FB",
  "测试平台"
]
```

**如何获取平台列表：**
1. 访问网站并登录
2. 进入任意数据统计页面
3. 展开平台下拉框
4. 复制所有选项的完整文本
5. 添加到配置文件中

### 6. 按钮配置 (buttons)

**导出按钮匹配规则：**
```json
"export_any_regex": "(导出|Export|下载|Download)"
```

**确认按钮匹配规则：**
```json
"confirm_any_regex": "(确定|OK|确认导出)"
```

**多按钮导出配置：**（用于推广渠道统计等需要多次导出的场景）
```json
"promotion_buttons": [
  { 
    "text_regex": "渠道质量|导出渠道质量", 
    "filename": "推广渠道统计-渠道质量_{date}.csv" 
  },
  { 
    "text_regex": "用户质量|导出用户质量", 
    "filename": "推广渠道统计-用户质量_{date}.csv" 
  }
]
```

---

## 常见场景

### 场景1: 完全相同的网站，只是测试环境和生产环境

创建两个配置文件：

**config_prod.json:**
```json
{
  "base_origin": "https://prod.example.com",
  // ... 其他配置相同
}
```

**config_test.json:**
```json
{
  "base_origin": "https://test.example.com",
  // ... 其他配置相同
}
```

**运行：**
```bash
# 生产环境
python scripts/main.py --config config_prod.json --tasks ops,ltv

# 测试环境
python scripts/main.py --config config_test.json --tasks ops,ltv
```

---

### 场景2: 不同网站，页面结构不同

1. 复制 `config_template.json` 为 `config_siteB.json`
2. 修改所有必要配置项（网址、路由、菜单、平台列表等）
3. 运行：
```bash
python scripts/main.py --config config_siteB.json --tasks ops,ltv
```

---

### 场景3: 只想使用菜单导航，不用路由跳转

**方法1**: 删除或注释掉 `force_routes` 配置
```json
{
  "base_origin": "https://example.com",
  // "force_routes": {},  // 注释掉或删除
  "menus": {
    "ops": ["数据统计", "运营统计"]
  }
}
```

**方法2**: 设置为空对象
```json
{
  "force_routes": {},
  "menus": {
    "ops": ["数据统计", "运营统计"]
  }
}
```

---

## 支持的任务类型 (--tasks)

| 任务代码 | 说明 | 是否需要选择平台 |
|---------|------|----------------|
| `ops` | 运营统计 | 否 |
| `ltv` | LTV数据 | 是 |
| `first_recharge_return` | 用户留存率(首充复登) | 是 |
| `first_recharge_recharge` | 用户留存率(首充复充) | 是 |
| `promotion` | 推广渠道统计 | 是 |
| `gift_type` | 赠送类型统计 | 是 |
| `daily_channel` | 每日渠道统计 | 是 |

**运行示例：**
```bash
# 单个任务
python scripts/main.py --config config.json --tasks ops

# 多个任务（逗号分隔，无空格）
python scripts/main.py --config config.json --tasks ops,ltv,promotion

# 所有任务
python scripts/main.py --config config.json --tasks ops,ltv,first_recharge_return,first_recharge_recharge,promotion,gift_type,daily_channel

# 无头模式运行（不显示浏览器窗口）
python scripts/main.py --config config.json --tasks ops,ltv --headless
```

---

## 故障排查

### 问题1: 找不到导出按钮
**解决**: 检查 `buttons.export_any_regex` 是否匹配按钮文本

### 问题2: 菜单点击失败
**解决**: 
1. 检查 `menus` 配置中的文本是否与页面完全一致
2. 查看 `_shots` 目录中的截图，确认菜单名称

### 问题3: 平台选择失败
**解决**: 
1. 检查 `selectors.platform_select_index` 是否正确（从0开始）
2. 确认 `manual_platform_targets` 中的文本与下拉框选项一致

### 问题4: 日期选择器无法打开
**解决**: 根据页面使用的UI框架调整 `date_open_strategy`

---

## 高级技巧

### 1. 调试模式
查看 `_shots` 目录中的截图，了解每一步的执行情况。

### 2. 使用 channels.txt 和 platforms.txt
这两个文件目前未被使用，可以作为平台列表的备份或参考。

### 3. 批处理脚本
使用 `run_all.bat` 或 `run_all.ps1` 自动执行多个配置文件：

**run_all.bat 示例：**
```batch
@echo off
echo Running Site 1...
python scripts/main.py --config config.json --tasks ops,ltv

echo Running Site 2...
python scripts/main.py --config config_site2.json --tasks ops,ltv

pause
```

---

## 总结

修改后的爬虫系统具有以下优势：

✅ **多网站支持**: 通过不同配置文件管理多个网站  
✅ **灵活配置**: 网址、路由、菜单都在配置文件中  
✅ **易于维护**: 无需修改代码，只需调整配置  
✅ **快速切换**: 运行时指定不同配置文件即可  

如有问题，请查看 `_shots` 目录中的截图进行调试。


