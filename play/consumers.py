# play/consumers.py
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from .engine import initial_state, apply_action
from .models import Player, Match, HeadToHead
from asgiref.sync import sync_to_async
import time

ROOMS = {}  # code -> {...}

def serialize_state(S):
    return {
        "board": S.board,
        "to_move": S.to_move,
        "in_hand": S.in_hand,
        "winner": S.winner,
        "turn_started_at": S.turn_started_at,
        "capture_pending": S.capture_pending,
        "capture_actor": S.capture_actor,
        "capture_opponent": S.capture_opponent,
    }

def players_payload(room):
    present_players = [v for v in room["mapping"].values() if v in (1,2)]
    ready = 1 in present_players and 2 in present_players
    names = room.get("names", {})
    return {"type":"players", "names": names, "ready": ready}

@sync_to_async
def record_result(code, p1_name, p2_name, winner):
    try:
        Match.objects.create(code=code, p1_name=p1_name or "", p2_name=p2_name or "", winner=winner)
    except Exception:
        pass
    if winner in (1,2) and p1_name and p2_name:
        wname = p1_name if winner==1 else p2_name
        lname = p2_name if winner==1 else p1_name
        wp,_ = Player.objects.get_or_create(name=wname)
        lp,_ = Player.objects.get_or_create(name=lname)
        wp.wins += 1; wp.save()
        lp.losses += 1; lp.save()
        h1,_ = HeadToHead.objects.get_or_create(player=wp, opponent_name=lname)
        h1.wins += 1; h1.save()
        h2,_ = HeadToHead.objects.get_or_create(player=lp, opponent_name=wname)
        h2.losses += 1; h2.save()

def ensure_room(code):
    room = ROOMS.get(code)
    if not room:
        room = ROOMS[code] = {
            "state": initial_state(),
            "mapping": {},
            "names": {},
            "roles": {},
            "started": False,
            "rps": {"picks": {1: None, 2: None}, "done": False},
        }
    return room

def resolve_rps(room):
    picks = room["rps"]["picks"]
    a, b = picks.get(1), picks.get(2)
    if not a or not b:
        return None
    if a == b:
        room["rps"]["picks"] = {1: None, 2: None}
        return {"type":"rps_result", "result":"draw"}
    beats = {"rock":"scissors", "scissors":"paper", "paper":"rock"}
    winner = 1 if beats[a]==b else 2
    S = room["state"]
    S.to_move = winner
    S.turn_started_at = time.time()
    room["started"] = True
    room["rps"]["done"] = True
    return {"type":"rps_result", "result":"win", "starter": winner}

class MatchConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.code = self.scope["url_route"]["kwargs"]["code"]
        self.group = f"match_{self.code}"
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()

        room = ensure_room(self.code)
        room["roles"][self.channel_name] = "spectator"
        await self.send_json({"type":"joined","who": 0, "state": serialize_state(room["state"]), "rps": room["rps"]})
        await self.channel_layer.group_send(self.group, {"type":"broadcast","payload": players_payload(room)})

    async def receive_json(self, content, **kwargs):
        room = ensure_room(self.code)
        S = room["state"]
        t = content.get("type")

        if t == "hello":
            name = (content.get("name") or "")[:24]
            role = content.get("role") or "player"
            room["roles"][self.channel_name] = role
            who = 0
            if role == "player":
                if room["names"].get(1) == name:
                    for ch, seat in list(room["mapping"].items()):
                        if seat == 1 and ch != self.channel_name:
                            room["mapping"].pop(ch, None)
                    room["mapping"][self.channel_name] = 1; who = 1
                elif room["names"].get(2) == name:
                    for ch, seat in list(room["mapping"].items()):
                        if seat == 2 and ch != self.channel_name:
                            room["mapping"].pop(ch, None)
                    room["mapping"][self.channel_name] = 2; who = 2
                else:
                    if 1 not in room["mapping"].values():
                        room["mapping"][self.channel_name] = 1; who = 1; room["names"][1] = name
                    elif 2 not in room["mapping"].values():
                        room["mapping"][self.channel_name] = 2; who = 2; room["names"][2] = name
                    else:
                        room["mapping"][self.channel_name] = 0; who = 0
            else:
                room["mapping"][self.channel_name] = 0; who = 0

            await self.send_json({"type":"seat","who": who})
            payload = players_payload(room)
            await self.channel_layer.group_send(self.group, {"type":"broadcast","payload": payload})

            if payload["ready"] and not room["rps"]["done"]:
                await self.channel_layer.group_send(self.group, {
                    "type":"broadcast",
                    "payload": {"type":"rps_required", "msg": "ابدأوا حجر/ورقة/مقص لتحديد من يبدأ"}
                })
            await self.send_json({"type":"state","state":serialize_state(S), "rps": room["rps"]})
            return

        if t == "rps_pick":
            me = room["mapping"].get(self.channel_name, 0)
            if me not in (1,2) or room["rps"]["done"]:
                return
            pick = content.get("pick")
            if pick not in ("rock","paper","scissors"):
                await self.send_json({"type":"error","error":"اختيار غير صحيح."}); return
            room["rps"]["picks"][me] = pick
            await self.channel_layer.group_send(self.group, {"type":"broadcast","payload":{"type":"rps_update"}})
            res = resolve_rps(room)
            if res:
                await self.channel_layer.group_send(self.group, {"type":"broadcast","payload": res})
                await self.channel_layer.group_send(self.group, {"type":"broadcast","payload":{"type":"state","state":serialize_state(S)}})
            return

        if t == "reset":
            ROOMS[self.code]["state"] = initial_state()
            room["started"] = False
            room["rps"] = {"picks": {1: None, 2: None}, "done": False}
            await self.channel_layer.group_send(self.group, {"type":"broadcast","payload":{"type":"state","state":serialize_state(ROOMS[self.code]["state"]), "rps": room["rps"]}})
            await self.channel_layer.group_send(self.group, {"type":"broadcast","payload": players_payload(room)})
            return

        if t == "timeout":
            me = room["mapping"].get(self.channel_name, 0)
            if me == S.to_move and not S.winner and room["started"]:
                events = apply_action(S, ("timeout", ()))
                await self.channel_layer.group_send(self.group, {"type":"broadcast","payload":{"type":"state","state":serialize_state(S), **events}})
            return

        # ... داخل receive_json في MatchConsumer

        if t == "action":
            me = room["mapping"].get(self.channel_name, 0)
            present = [v for v in room["mapping"].values() if v in (1, 2)]
            if not (1 in present and 2 in present):
                await self.send_json({"type": "error", "error": "بانتظار لاعب آخر."});
                return
            if not room["rps"]["done"]:
                await self.send_json({"type": "error", "error": "ابدأوا بحجر/ورقة/مقص أولًا."});
                return

            typ, args = content.get("action", [None, None])

            # إذا كنا في وضع السحب من الملعب: لا يُسمح إلا بـ capture
            if S.capture_pending:
                if typ != "capture":
                    await self.send_json({"type": "error", "error": "اختر قطعة للسحب."});
                    return
                if me != S.capture_actor:
                    await self.send_json({"type": "error", "error": "ليس دورك لاختيار القطعة."});
                    return
                try:
                    events = apply_action(S, ("capture", tuple(args)))
                except Exception as e:
                    await self.send_json({"type": "error", "error": str(e)});
                    return

                payload = {"type": "state", "state": serialize_state(S)}
                if events.get("need_capture"):
                    payload["need_capture"] = events["need_capture"]
                    # أعِد دائمًا قائمة القطع المسموح بها
                    payload["removable_indices"] = [i for i, v in enumerate(S.board) if v == S.capture_opponent]
                await self.channel_layer.group_send(self.group, {"type": "broadcast", "payload": payload})

                if S.winner in (1, 2):
                    p1 = room["names"].get(1, "");
                    p2 = room["names"].get(2, "")
                    await record_result(self.code, p1, p2, S.winner)
                return

            # خلاف ذلك: place/move بشكل طبيعي
            if me not in (1, 2) or me != S.to_move or S.winner:
                await self.send_json({"type": "error", "error": "ليس دورك."});
                return
            try:
                events = apply_action(S, (typ, tuple(args)))
            except Exception as e:
                await self.send_json({"type": "error", "error": str(e)});
                return

            payload = {"type": "state", "state": serialize_state(S)}
            if events.get("removed_from_hand"):
                payload["removed_from_hand"] = events["removed_from_hand"]
            if events.get("need_capture"):
                payload["need_capture"] = events["need_capture"]
                payload["removable_indices"] = events.get("removable_indices") or \
                                               [i for i, v in enumerate(S.board) if v == S.capture_opponent]

            await self.channel_layer.group_send(self.group, {"type": "broadcast", "payload": payload})

            if S.winner in (1, 2):
                p1 = room["names"].get(1, "");
                p2 = room["names"].get(2, "")
                await record_result(self.code, p1, p2, S.winner)
            return

        await self.send_json({"type":"error","error":"Unknown message"})

    async def broadcast(self, event):
        await self.send_json(event["payload"])

    async def disconnect(self, code):
        await self.channel_layer.group_discard(self.group, self.channel_name)
        room = ROOMS.get(self.code)
        if room:
            room["mapping"].pop(self.channel_name, None)
            room["roles"].pop(self.channel_name, None)
            await self.channel_layer.group_send(self.group, {"type":"broadcast","payload": players_payload(room)})
