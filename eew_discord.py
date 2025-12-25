import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
import time
import math
import threading
import traceback

# ====== 設定區 ======
EEW_API = "https://twearthquake.zapto.org:30007/api/web/initialization"
DISCORD_WEBHOOK = "https://discord.com/api/webhooks/1453649807754395751/6co3AOr353SPxjDf9jO4dZ-X2Zd-ET7H7bDTHVTvoY3BehqH3PcMuash3WPY8GZ6e-L4"

MY_LAT = 25.0330
MY_LON = 121.5654

S_WAVE_SPEED = 3.5  # km/s

# ====== 工具 ======
def haversine(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )
    return R * 2 * math.asin(math.sqrt(a))


def send_discord(content):
    r = requests.post(
        DISCORD_WEBHOOK,
        json={"username": "地震速報", "content": content},
        timeout=5
    )
    return r.json() if r.status_code == 200 else None


def edit_discord(msg_id, content):
    requests.patch(
        f"{DISCORD_WEBHOOK}/messages/{msg_id}",
        json={"content": content},
        timeout=5
    )


def build_msg(eq, tag, eta):
    return (
        f"{tag} **地震速報（EEW）**\n\n"
        f"📍 震央：{eq['location']}\n"
        f"📏 規模：M{eq['mag']}\n"
        f"⬇️ 深度：{eq['depth']} km\n"
        f"📐 距離你：約 {int(eq['distance'])} km\n\n"
        f"⏱ **S 波 {eta} 秒後抵達**"
    )


# ====== 倒數執行緒 ======
def countdown_thread(eid):
    while True:
        event = event_cache.get(eid)
        if not event or event["cancelled"]:
            return

        if event["eta"] <= 0:
            edit_discord(event["msg_id"], "🔴 **S 波已抵達，請注意安全**")
            return

        edit_discord(
            event["msg_id"],
            build_msg(event["eq"], event["tag"], event["eta"])
        )
        event["eta"] -= 1
        time.sleep(1)


# ====== 主程式 ======
event_cache = {}

print("EEW Discord Bot 啟動中（v0.5 官方等級）")
send_discord("🧪 EEW Bot 啟動（S 波同步更新）")

while True:
    try:
        data = requests.get(EEW_API, timeout=5, verify=False).json()
        earthquakes = data.get("earthquake", [])
        current_ids = set()

        for eq in earthquakes:
            eid = eq.get("id")
            if not eid:
                continue
            current_ids.add(eid)

            lat = eq.get("latitude")
            lon = eq.get("longitude")
            if not lat or not lon:
                continue

            distance = haversine(MY_LAT, MY_LON, lat, lon)
            eta = int(distance / S_WAVE_SPEED)

            new_eq = {
                "location": eq.get("location", "未知"),
                "mag": eq.get("magnitude", 0),
                "depth": eq.get("depth", "?"),
                "distance": distance,
            }

            # ====== 第一報 ======
            if eid not in event_cache:
                resp = send_discord(build_msg(new_eq, "🟡", eta))
                if not resp:
                    continue

                event_cache[eid] = {
                    "msg_id": resp["id"],
                    "eq": new_eq,
                    "eta": eta,
                    "tag": "🟡",
                    "cancelled": False,
                }

                threading.Thread(
                    target=countdown_thread,
                    args=(eid,),
                    daemon=True
                ).start()
                continue

            cached = event_cache[eid]

            # ====== 取消報 ======
            if eq.get("status") == "cancel" and not cached["cancelled"]:
                cached["cancelled"] = True
                edit_discord(cached["msg_id"], "🔴 **地震速報取消**")
                continue

            # ====== 更正報 ======
            if new_eq != cached["eq"]:
                cached["eq"] = new_eq
                cached["eta"] = eta
                cached["tag"] = "🟠（更正）"

        # ====== API 消失自動取消 ======
        for eid in list(event_cache.keys()):
            if eid not in current_ids and not event_cache[eid]["cancelled"]:
                event_cache[eid]["cancelled"] = True
                edit_discord(event_cache[eid]["msg_id"], "🔴 **地震速報取消（自動）**")

    except Exception:
        print("錯誤，等待重試")
        traceback.print_exc()

    time.sleep(5)
