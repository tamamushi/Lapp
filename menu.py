"""Install a sample rich menu on a test LINE channel."""
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

token = os.environ["LINE_CHANNEL_ACCESS_TOKEN"]
def post(url, data, kind):
    headers = {"Authorization": "Bearer " + token, "Content-Type": kind}
    with urlopen(Request(url, data=data, headers=headers), timeout=30) as reply:
        return reply.read()

api = "https://api.line.me/v2/bot"
areas = [{"bounds": {"x": i*1250, "y": 0, "width": 1250, "height": 843},
          "action": {"type": "message", "text": label}}
         for i, label in enumerate(["お問い合わせ", "利用案内"])]
menu = {"size": {"width": 2500, "height": 843}, "selected": True,
        "name": "試験用メニュー", "chatBarText": "メニュー", "areas": areas}
menu_id = json.loads(post(api+"/richmenu", json.dumps(menu).encode(), "application/json"))["richMenuId"]
print(menu_id, flush=True)
post("https://api-data.line.me/v2/bot/richmenu/"+menu_id+"/content",
     Path(__file__).with_name("menu.png").read_bytes(), "image/png")
post(api+"/user/all/richmenu/"+menu_id, b"", "application/json")
