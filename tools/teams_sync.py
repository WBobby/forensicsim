"""
Teams 自动同步工具
自动打开 Teams 指定 channel，触发数据同步到 IndexedDB
然后解析最新数据
"""

import shutil
import subprocess
import time
from pathlib import Path

import pyautogui
import pywinauto
from pywinauto import Desktop

# Teams IndexedDB 路径 (WV2Profile_tfw 是 Teams 新版的配置文件)
TEAMS_INDEXEDDB_PATH = Path.home() / "AppData/Local/Packages/MSTeams_8wekyb3d8bbwe/LocalCache/Microsoft/MSTeams/EBWebView/WV2Profile_tfw/IndexedDB/https_teams.microsoft.com_0.indexeddb.leveldb"
TEAMS_BLOB_PATH = Path.home() / "AppData/Local/Packages/MSTeams_8wekyb3d8bbwe/LocalCache/Microsoft/MSTeams/EBWebView/WV2Profile_tfw/IndexedDB/https_teams.microsoft.com_0.indexeddb.blob"

# 备份目标路径
BACKUP_PATH = Path(r"C:\backup-team\IndexedDB")


def find_teams_window():
    """查找 Teams 窗口"""
    try:
        desktop = Desktop(backend="uia")
        windows = desktop.windows()
        for win in windows:
            title = win.window_text()
            if "Microsoft Teams" in title or "Teams" in title:
                return win
    except Exception as e:
        print(f"Error finding Teams window: {e}")
    return None


def open_teams():
    """打开 Teams 应用"""
    print("Opening Microsoft Teams...")
    # 使用 Windows 搜索打开 Teams
    pyautogui.hotkey('win', 's')
    time.sleep(0.5)
    pyautogui.typewrite('Microsoft Teams', interval=0.05)
    time.sleep(1)
    pyautogui.press('enter')
    time.sleep(5)  # 等待 Teams 启动


def search_and_open_channel(channel_name: str):
    """使用搜索功能打开指定 channel"""
    print(f"Searching for channel: {channel_name}")

    # 使用 Ctrl+E 打开搜索 (Teams 快捷键)
    pyautogui.hotkey('ctrl', 'e')
    time.sleep(1)

    # 输入 channel 名称
    pyautogui.typewrite(channel_name, interval=0.03)
    time.sleep(2)

    # 按下箭头键选择结果并回车
    pyautogui.press('down')
    time.sleep(0.5)
    pyautogui.press('enter')
    time.sleep(3)

    print("Channel opened, waiting for sync...")


def wait_for_sync(seconds: int = 10):
    """等待数据同步"""
    print(f"Waiting {seconds} seconds for data sync...")
    for i in range(seconds):
        time.sleep(1)
        print(f"  {seconds - i} seconds remaining...")


def scroll_to_load_messages(scroll_count: int = 5):
    """滚动页面加载更多消息"""
    print(f"Scrolling to load messages...")
    for i in range(scroll_count):
        pyautogui.scroll(3)  # 向上滚动
        time.sleep(0.5)
    # 滚动回底部
    for i in range(scroll_count):
        pyautogui.scroll(-3)
        time.sleep(0.3)


def copy_file_ignore_errors(src: Path, dst: Path):
    """复制单个文件，忽略权限错误"""
    try:
        shutil.copy2(src, dst)
        return True
    except (PermissionError, OSError) as e:
        # 跳过被锁定的文件 (LOCK, LOG 等)
        return False


def copy_indexeddb(dest_path: Path):
    """复制 IndexedDB 到备份目录（跳过被锁定的文件）"""
    print(f"\nCopying IndexedDB to {dest_path}")

    # 确保目标目录存在
    dest_path.mkdir(parents=True, exist_ok=True)

    # 复制 leveldb 文件夹
    leveldb_dest = dest_path / "https_teams.microsoft.com_0.indexeddb.leveldb"
    if leveldb_dest.exists():
        shutil.rmtree(leveldb_dest, ignore_errors=True)
    leveldb_dest.mkdir(parents=True, exist_ok=True)

    if TEAMS_INDEXEDDB_PATH.exists():
        copied = 0
        skipped = 0
        for src_file in TEAMS_INDEXEDDB_PATH.iterdir():
            dst_file = leveldb_dest / src_file.name
            if src_file.is_file():
                if copy_file_ignore_errors(src_file, dst_file):
                    copied += 1
                else:
                    skipped += 1
        print(f"  Copied leveldb: {copied} files, skipped {skipped} locked files")
    else:
        print(f"  WARNING: IndexedDB path not found: {TEAMS_INDEXEDDB_PATH}")
        return False

    # 复制 blob 文件夹 (递归)
    blob_dest = dest_path / "https_teams.microsoft.com_0.indexeddb.blob"
    if blob_dest.exists():
        shutil.rmtree(blob_dest, ignore_errors=True)

    if TEAMS_BLOB_PATH.exists():
        shutil.copytree(TEAMS_BLOB_PATH, blob_dest, ignore_dangling_symlinks=True,
                       copy_function=lambda s, d: copy_file_ignore_errors(Path(s), Path(d)))
        print(f"  Copied blob folder")

    return True


def run_parser(backup_path: Path, output_path: Path):
    """运行解析器"""
    print(f"\nRunning parser...")

    parser_exe = Path(__file__).parent.parent / "dist" / "ms_teams_parser.exe"
    leveldb_path = backup_path / "https_teams.microsoft.com_0.indexeddb.leveldb"
    blob_path = backup_path / "https_teams.microsoft.com_0.indexeddb.blob"

    cmd = [
        str(parser_exe),
        "-f", str(leveldb_path),
        "-o", str(output_path)
    ]

    if blob_path.exists():
        cmd.extend(["-b", str(blob_path)])

    result = subprocess.run(cmd, capture_output=True, text=True)
    print(result.stdout)
    if result.returncode != 0:
        print(f"Parser error: {result.stderr}")
        return False
    return True


def sync_and_parse(channel_name: str, output_path: Path = None):
    """完整的同步和解析流程"""
    if output_path is None:
        output_path = Path(__file__).parent.parent / "teams_output.json"

    print("=" * 60)
    print("Teams Auto Sync & Parse")
    print("=" * 60)

    # 1. 查找或打开 Teams
    teams_win = find_teams_window()
    if not teams_win:
        open_teams()
        time.sleep(3)
        teams_win = find_teams_window()

    if teams_win:
        print(f"Found Teams window: {teams_win.window_text()}")
        try:
            teams_win.set_focus()
        except Exception:
            pass
        time.sleep(1)
    else:
        print("Could not find Teams window. Please open Teams manually.")
        input("Press Enter when Teams is open...")

    # 2. 搜索并打开 channel
    search_and_open_channel(channel_name)

    # 3. 滚动加载消息
    scroll_to_load_messages(5)

    # 4. 等待同步
    wait_for_sync(5)

    # 5. 复制 IndexedDB
    if not copy_indexeddb(BACKUP_PATH):
        print("Failed to copy IndexedDB")
        return False

    # 6. 运行解析器
    if not run_parser(BACKUP_PATH, output_path):
        print("Failed to run parser")
        return False

    print("\n" + "=" * 60)
    print(f"Done! Output saved to: {output_path}")
    print("=" * 60)
    return True


def get_messages_from_json(json_path: Path, channel_keyword: str = None, since_date: str = None) -> list:
    """从 JSON 文件读取消息"""
    import json

    if not json_path.exists():
        return []

    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    messages = [item for item in data if item.get('record_type') == 'message']

    # 按 channel 关键词过滤
    if channel_keyword:
        keyword_lower = channel_keyword.lower()
        filtered = []
        for msg in messages:
            msg_str = json.dumps(msg, default=str).lower()
            if keyword_lower in msg_str:
                filtered.append(msg)
        messages = filtered

    # 按日期过滤
    if since_date:
        messages = [m for m in messages if str(m.get('createdTime', '')) >= since_date]

    # 按时间排序
    messages.sort(key=lambda x: str(x.get('createdTime', '')), reverse=True)

    return messages


def print_messages(messages: list, max_count: int = 20):
    """打印消息列表"""
    import re

    for msg in messages[:max_count]:
        created = msg.get('createdTime', '')
        creator = msg.get('creator', 'Unknown')
        content = str(msg.get('content', ''))

        # 清理 HTML 标签
        content = re.sub(r'<[^>]+>', '', content)
        content = content.replace('\n', ' ').strip()
        if len(content) > 150:
            content = content[:150] + '...'

        print(f"[{created}]")
        print(f"  From: {creator}")
        print(f"  {content}")
        print("-" * 60)


def auto_refresh_loop(channel_name: str, interval_minutes: int = 5,
                      output_path: Path = None, target_date: str = None):
    """定时自动刷新循环"""
    import json
    from datetime import datetime

    if output_path is None:
        output_path = Path(__file__).parent.parent / "teams_output.json"

    if target_date is None:
        target_date = datetime.now().strftime('%Y-%m-%d')

    print("=" * 60)
    print(f"Teams Auto-Refresh Monitor")
    print(f"Channel: {channel_name}")
    print(f"Refresh interval: {interval_minutes} minutes")
    print(f"Target date: {target_date}")
    print(f"Press Ctrl+C to stop")
    print("=" * 60)

    last_message_count = 0
    refresh_count = 0

    while True:
        try:
            refresh_count += 1
            print(f"\n[Refresh #{refresh_count}] {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

            # 执行同步
            sync_and_parse(channel_name, output_path)

            # 读取并显示目标日期的消息
            messages = get_messages_from_json(output_path, since_date=target_date)

            new_count = len(messages)
            if new_count > last_message_count:
                print(f"\n*** Found {new_count - last_message_count} new message(s)! ***\n")
                print_messages(messages[:5])  # 显示最新5条
            else:
                print(f"No new messages. Total messages since {target_date}: {new_count}")

            last_message_count = new_count

            # 等待下一次刷新
            print(f"\nNext refresh in {interval_minutes} minutes...")
            time.sleep(interval_minutes * 60)

        except KeyboardInterrupt:
            print("\n\nStopped by user.")
            break
        except Exception as e:
            print(f"Error: {e}")
            print(f"Retrying in {interval_minutes} minutes...")
            time.sleep(interval_minutes * 60)


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage:")
        print("  One-time sync:  python teams_sync.py <channel_name> [output_path]")
        print("  Auto-refresh:   python teams_sync.py <channel_name> --auto [interval_minutes]")
        print()
        print("Examples:")
        print("  python teams_sync.py 'Gardening - ROCM-PyTorch'")
        print("  python teams_sync.py 'Gardening - ROCM-PyTorch' --auto 5")
        sys.exit(1)

    channel_name = sys.argv[1]

    if '--auto' in sys.argv:
        # 自动刷新模式
        interval = 5  # 默认5分钟
        auto_idx = sys.argv.index('--auto')
        if auto_idx + 1 < len(sys.argv) and sys.argv[auto_idx + 1].isdigit():
            interval = int(sys.argv[auto_idx + 1])
        auto_refresh_loop(channel_name, interval_minutes=interval)
    else:
        # 单次同步模式
        output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else None
        sync_and_parse(channel_name, output_path)
