# Teams 实时消息获取方案

由于 Teams IndexedDB 缓存不是实时的（数据延迟可达数天），这里提供几种获取实时消息的方案。

## 方案 1: Power Automate + Webhook（推荐，无需开发者权限）

### 步骤：

1. **创建 Power Automate Flow**
   - 访问 https://make.powerautomate.com
   - 创建新的自动化云端流
   - 触发器选择: "When a new channel message is added" (Microsoft Teams)
   - 选择你的 Team 和 Channel (Gardening - ROCM-PyTorch)

2. **添加操作: HTTP Webhook**
   - 添加 "HTTP" 操作
   - 方法: POST
   - URI: 你的 webhook 接收地址（可以用本地 ngrok 或云服务）
   - Body:
   ```json
   {
     "message": "@{triggerOutputs()?['body/body/content']}",
     "from": "@{triggerOutputs()?['body/from/user/displayName']}",
     "time": "@{triggerOutputs()?['body/createdDateTime']}",
     "channel": "Gardening - ROCM-PyTorch"
   }
   ```

3. **本地接收 Webhook**
   运行 `tools/webhook_receiver.py` 接收并保存消息。

## 方案 2: Teams 桌面通知 + 屏幕读取

使用 pyautogui 读取 Teams 通知弹窗内容。

## 方案 3: 定期刷新 + 强制同步

Teams 会在以下情况同步 IndexedDB：
- 切换到其他 channel 再切回来
- 滚动历史消息
- 关闭并重新打开 Teams

运行 `tools/teams_sync.py` 可自动执行这些操作。

## 当前限制

Teams 新版 (v2.0) 使用 WebView2，其 IndexedDB 主要用于：
- 离线消息缓存
- 搜索历史
- 用户偏好设置

**不是实时消息存储**。实时消息通过 WebSocket 直接显示，仅在特定时机写入 IndexedDB。

## 推荐做法

对于需要实时监控 channel 消息的场景，建议：
1. 使用 Power Automate（最简单）
2. 或请求 IT 管理员开通 Graph API 权限
