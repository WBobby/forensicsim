"""
Teams Graph API - 直接从 Microsoft Graph API 获取 Teams 消息
无需依赖本地 IndexedDB 缓存
"""

import json
import webbrowser
from datetime import datetime, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

import msal
import requests

# Azure AD 应用配置 - 需要在 Azure Portal 注册应用
# https://portal.azure.com/#blade/Microsoft_AAD_RegisteredApps/ApplicationsListBlade
CLIENT_ID = "YOUR_CLIENT_ID"  # 替换为你的 Azure AD 应用 ID
TENANT_ID = "YOUR_TENANT_ID"  # 替换为你的租户 ID (或 "common")
REDIRECT_URI = "http://localhost:8400"

# Graph API 权限范围
SCOPES = [
    "ChannelMessage.Read.All",
    "Team.ReadBasic.All",
    "Channel.ReadBasic.All",
    "User.Read"
]

class AuthHandler(BaseHTTPRequestHandler):
    """处理 OAuth 回调"""
    auth_code = None

    def do_GET(self):
        query = parse_qs(urlparse(self.path).query)
        if 'code' in query:
            AuthHandler.auth_code = query['code'][0]
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(b'<html><body><h1>Authentication successful!</h1><p>You can close this window.</p></body></html>')
        else:
            self.send_response(400)
            self.end_headers()

    def log_message(self, format, *args):
        pass  # 静默日志


class TeamsGraphAPI:
    def __init__(self, client_id: str, tenant_id: str):
        self.client_id = client_id
        self.tenant_id = tenant_id
        self.access_token = None
        self.app = msal.PublicClientApplication(
            client_id,
            authority=f"https://login.microsoftonline.com/{tenant_id}"
        )

    def authenticate_interactive(self) -> bool:
        """交互式登录获取 token"""
        # 尝试从缓存获取 token
        accounts = self.app.get_accounts()
        if accounts:
            result = self.app.acquire_token_silent(SCOPES, account=accounts[0])
            if result and "access_token" in result:
                self.access_token = result["access_token"]
                print("Using cached token")
                return True

        # 需要交互式登录
        auth_url = self.app.get_authorization_request_url(SCOPES, redirect_uri=REDIRECT_URI)
        print(f"Opening browser for authentication...")
        webbrowser.open(auth_url)

        # 启动本地服务器接收回调
        server = HTTPServer(('localhost', 8400), AuthHandler)
        server.handle_request()

        if AuthHandler.auth_code:
            result = self.app.acquire_token_by_authorization_code(
                AuthHandler.auth_code,
                scopes=SCOPES,
                redirect_uri=REDIRECT_URI
            )
            if "access_token" in result:
                self.access_token = result["access_token"]
                print("Authentication successful!")
                return True
            else:
                print(f"Authentication failed: {result.get('error_description')}")
        return False

    def _request(self, endpoint: str, params: dict = None) -> dict:
        """发送 Graph API 请求"""
        headers = {"Authorization": f"Bearer {self.access_token}"}
        url = f"https://graph.microsoft.com/v1.0{endpoint}"
        response = requests.get(url, headers=headers, params=params)
        response.raise_for_status()
        return response.json()

    def get_joined_teams(self) -> list:
        """获取用户加入的所有 Teams"""
        result = self._request("/me/joinedTeams")
        return result.get("value", [])

    def get_channels(self, team_id: str) -> list:
        """获取 Team 的所有 channels"""
        result = self._request(f"/teams/{team_id}/channels")
        return result.get("value", [])

    def get_channel_messages(self, team_id: str, channel_id: str,
                             since: datetime = None, top: int = 50) -> list:
        """获取 channel 的消息"""
        endpoint = f"/teams/{team_id}/channels/{channel_id}/messages"
        params = {"$top": top}

        messages = []
        result = self._request(endpoint, params)
        messages.extend(result.get("value", []))

        # 处理分页
        while "@odata.nextLink" in result:
            next_url = result["@odata.nextLink"]
            response = requests.get(next_url, headers={"Authorization": f"Bearer {self.access_token}"})
            result = response.json()
            messages.extend(result.get("value", []))

        # 按时间过滤
        if since:
            messages = [m for m in messages
                       if datetime.fromisoformat(m["createdDateTime"].replace("Z", "+00:00")) >= since]

        return messages

    def get_message_replies(self, team_id: str, channel_id: str, message_id: str) -> list:
        """获取消息的回复"""
        endpoint = f"/teams/{team_id}/channels/{channel_id}/messages/{message_id}/replies"
        result = self._request(endpoint)
        return result.get("value", [])

    def find_channel_by_name(self, channel_name: str) -> tuple:
        """按名称查找 channel，返回 (team_id, channel_id, channel_info)"""
        teams = self.get_joined_teams()
        for team in teams:
            channels = self.get_channels(team["id"])
            for channel in channels:
                if channel_name.lower() in channel["displayName"].lower():
                    return team["id"], channel["id"], channel
        return None, None, None


def get_today_messages(channel_name: str, client_id: str, tenant_id: str):
    """获取指定 channel 今天的所有消息"""
    api = TeamsGraphAPI(client_id, tenant_id)

    if not api.authenticate_interactive():
        print("Authentication failed!")
        return []

    print(f"\nSearching for channel: {channel_name}")
    team_id, channel_id, channel_info = api.find_channel_by_name(channel_name)

    if not channel_id:
        print(f"Channel '{channel_name}' not found!")
        print("\nAvailable teams and channels:")
        for team in api.get_joined_teams():
            print(f"\nTeam: {team['displayName']}")
            for channel in api.get_channels(team["id"]):
                print(f"  - {channel['displayName']}")
        return []

    print(f"Found channel: {channel_info['displayName']}")

    # 获取今天的消息
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    messages = api.get_channel_messages(team_id, channel_id, since=today)

    print(f"\nFound {len(messages)} messages today\n")

    all_messages = []
    for msg in messages:
        # 获取主消息
        msg_data = {
            "id": msg["id"],
            "created": msg["createdDateTime"],
            "from": msg.get("from", {}).get("user", {}).get("displayName", "Unknown"),
            "content": msg.get("body", {}).get("content", ""),
            "replies": []
        }

        # 获取回复
        replies = api.get_message_replies(team_id, channel_id, msg["id"])
        for reply in replies:
            msg_data["replies"].append({
                "created": reply["createdDateTime"],
                "from": reply.get("from", {}).get("user", {}).get("displayName", "Unknown"),
                "content": reply.get("body", {}).get("content", "")
            })

        all_messages.append(msg_data)

    return all_messages


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python teams_graph_api.py <channel_name>")
        print("Example: python teams_graph_api.py 'Gardening - ROCM-PyTorch'")
        print("\nNote: You need to configure CLIENT_ID and TENANT_ID first.")
        sys.exit(1)

    channel_name = sys.argv[1]

    if CLIENT_ID == "YOUR_CLIENT_ID":
        print("ERROR: Please configure CLIENT_ID and TENANT_ID in the script.")
        print("\nTo get these values:")
        print("1. Go to https://portal.azure.com")
        print("2. Navigate to Azure Active Directory > App registrations")
        print("3. Create a new registration or use existing one")
        print("4. Copy the Application (client) ID and Directory (tenant) ID")
        print("5. Add 'http://localhost:8400' as a redirect URI")
        print("6. Grant the required API permissions (ChannelMessage.Read.All, etc.)")
        sys.exit(1)

    messages = get_today_messages(channel_name, CLIENT_ID, TENANT_ID)

    for msg in messages:
        print(f"[{msg['created']}] {msg['from']}:")
        print(f"  {msg['content'][:200]}...")
        if msg['replies']:
            print(f"  ({len(msg['replies'])} replies)")
        print("-" * 60)
