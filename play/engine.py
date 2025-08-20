# play/engine.py
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
import time

# نفس ترتيب النقاط في الواجهة (SVG)
P = [
    (40,40),(320,40),(600,40),
    (100,100),(320,100),(540,100),
    (160,160),(320,160),(480,160),
    (40,320),(100,320),(160,320),
    (480,320),(540,320),(600,320),
    (160,480),(320,480),(480,480),
    (100,540),(320,540),(540,540),
    (40,600),(320,600),(600,600),
]


DIAG_PAIRS: set[tuple[int, int]] = set()


def build_neighbors() -> Dict[int, List[int]]:
    """
    الجيران المسموحون:
      - نفس x ولا توجد عقدة بينهما => جار عمودي.
      - نفس y ولا توجد عقدة بينهما => جار أفقي.
      - مائل قصير فقط: |dx| = |dy| = 60 ( خطوة واحدة 45° ).
    يمنع أي قفزات طويلة سواء أفقي/عمودي/مائل.
    """
    n = len(P)
    NEI: Dict[int, List[int]] = {i: [] for i in range(n)}

    for i, (xi, yi) in enumerate(P):
        for j, (xj, yj) in enumerate(P):
            if i == j:
                continue

            # عمودي بدون نقطة وسيطة
            if xi == xj:
                ymin, ymax = sorted((yi, yj))
                between = any(
                    (k not in (i, j)) and P[k][0] == xi and ymin < P[k][1] < ymax
                    for k in range(n)
                )
                if not between:
                    NEI[i].append(j)
                    continue

            # أفقي بدون نقطة وسيطة
            if yi == yj:
                xmin, xmax = sorted((xi, xj))
                between = any(
                    (k not in (i, j)) and P[k][1] == yi and xmin < P[k][0] < xmax
                    for k in range(n)
                )
                if not between:
                    NEI[i].append(j)
                    continue

            # مائل قصير فقط (خطوة واحدة 60px)
            dx, dy = abs(xi - xj), abs(yi - yj)
            if dx == 60 and dy == 60:
                NEI[i].append(j)

    for i in range(n):
        NEI[i] = sorted(set(NEI[i]))
    return NEI


NEI = build_neighbors()


# ثلاثيات (mills): المستقيمة + الزوايا عبر المربعات
MILLS = [
    # الأفقية
    (0,1,2), (3,4,5), (6,7,8),
    (9,10,11), (12,13,14),
    (15,16,17), (18,19,20), (21,22,23),
    # الرأسية
    (0,9,21), (3,10,18), (6,11,15),
    (1,4,7), (16,19,22),
    (8,12,17), (5,13,20), (2,14,23),
    # زوايا عبر المربعات
    (0,3,6), (2,5,8), (21,18,15), (23,20,17),
]

def mills_through(idx:int, board:List[int], player:int)->int:
    c = 0
    for a,b,c3 in MILLS:
        if idx in (a,b,c3) and board[a]==board[b]==board[c3]==player:
            c += 1
    return c

@dataclass
class State:
    board: List[int] = field(default_factory=lambda: [0]*24)  # 0 empty, 1 P1, 2 P2
    to_move: int = 1
    in_hand: Dict[int,int] = field(default_factory=lambda:{1:12,2:12})
    winner: Optional[int] = None
    turn_started_at: float = field(default_factory=lambda: time.time())

    # وضعية السحب من الملعب
    capture_pending: int = 0
    capture_actor: Optional[int] = None
    capture_opponent: Optional[int] = None

    def pieces_on_board(self, p:int)->int:
        return sum(1 for v in self.board if v==p)

    def total_pieces(self, p:int)->int:
        return self.pieces_on_board(p) + self.in_hand[p]

    def reset_turn_timer(self):
        self.turn_started_at = time.time()

def can_move_any(board:List[int], player:int)->bool:
    count = sum(1 for v in board if v==player)
    empty_exists = any(v==0 for v in board)
    if count <= 3:  # الطيران
        return empty_exists
    for i,v in enumerate(board):
        if v==player:
            for n in NEI[i]:
                if board[n]==0:
                    return True
    return False

def _finish_turn_and_check_win(state:State, opp:int):
    # الفوز يُفحص بعد انتهاء وضع الخصم
    if state.in_hand[opp] == 0:
        if state.pieces_on_board(opp) < 3 or not can_move_any(state.board, opp):
            state.winner = 3 - opp
            return
    state.to_move = opp
    state.reset_turn_timer()

def _start_capture(state:State, captures:int, actor:int, opponent:int):
    state.capture_pending = captures
    state.capture_actor = actor
    state.capture_opponent = opponent

def apply_action(state:State, action:Tuple[str,Tuple]):
    """
    يعيد dict قد تحوي:
      - notice
      - removed_from_hand (int)
      - need_capture (int)
      - removable_indices (List[int])
    """
    typ, args = action
    p = state.to_move
    events: Dict[str, object] = {}

    if state.winner:
        return events

    # أثناء وضعية السحب من الملعب لا يُسمح إلا بـ capture/timeout
    if state.capture_pending and typ not in ("capture", "timeout"):
        raise ValueError("يجب اختيار قطعة للسحب أولًا")

    # تمرير الوقت
    if typ == "timeout":
        state.capture_pending = 0
        state.capture_actor = None
        state.capture_opponent = None
        state.to_move = 3 - p
        state.reset_turn_timer()
        return {"notice": "انتهى الوقت! تم تمرير الدور."}

    # تنفيذ السحب من الملعب
    if typ == "capture":
        (idx,) = args
        if not state.capture_pending or state.capture_actor != p:
            raise ValueError("ليس دورك للسحب")
        if state.board[idx] != state.capture_opponent:
            raise ValueError("يجب اختيار قطعة خصم على اللوح")
        state.board[idx] = 0
        state.capture_pending -= 1
        if state.capture_pending == 0:
            opp = 3 - p
            state.capture_actor = None
            state.capture_opponent = None
            _finish_turn_and_check_win(state, opp)
        else:
            events["need_capture"] = state.capture_pending
        return events

    # مرحلة الوضع
    if state.in_hand[p] > 0:
        if typ!="place": raise ValueError("يجب وضع قطعة")
        (idx,) = args
        if state.board[idx]!=0: raise ValueError("الخانة غير فارغة")
        state.board[idx] = p
        state.in_hand[p] -= 1

        m = mills_through(idx, state.board, p)
        if m > 0:
            opp = 3-p
            take_hand = min(m, state.in_hand[opp])
            if take_hand:
                state.in_hand[opp] -= take_hand
                events["removed_from_hand"] = take_hand
            remaining = m - take_hand
            if remaining > 0 and state.pieces_on_board(opp) > 0:
                _start_capture(state, remaining, actor=p, opponent=opp)
                events["need_capture"] = remaining
                events["removable_indices"] = [i for i,v in enumerate(state.board) if v==opp]
                return events

        opp = 3-p
        _finish_turn_and_check_win(state, opp)
        return events

    # مرحلة التحريك (يشمل المائل) باستخدام NEI
    if typ!="move": raise ValueError("حركة غير صالحة")
    src, dst = args
    if state.board[src]!=p or state.board[dst]!=0:
        raise ValueError("نقلة غير صالحة")
    flying = state.pieces_on_board(p) <= 3
    if not flying and dst not in NEI[src]:
        raise ValueError("يجب التحريك إلى مربع مجاور (أفقي/رأسي/مائل)")

    state.board[src] = 0
    state.board[dst] = p

    m = mills_through(dst, state.board, p)
    if m > 0:
        opp = 3-p
        take_hand = min(m, state.in_hand[opp])
        if take_hand:
            state.in_hand[opp] -= take_hand
            events["removed_from_hand"] = take_hand
        remaining = m - take_hand
        if remaining > 0 and state.pieces_on_board(opp) > 0:
            _start_capture(state, remaining, actor=p, opponent=opp)
            events["need_capture"] = remaining
            events["removable_indices"] = [i for i,v in enumerate(state.board) if v==opp]
            return events

    opp = 3-p
    _finish_turn_and_check_win(state, opp)
    return events

def initial_state()->State:
    return State()
