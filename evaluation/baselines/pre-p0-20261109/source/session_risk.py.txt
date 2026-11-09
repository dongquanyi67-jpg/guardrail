"""有界单进程连续探测识别：只告警，不新增封禁。"""

from dataclasses import dataclass
import math
from threading import Lock
from time import monotonic
from typing import Callable, Dict


@dataclass(frozen=True)
class RiskObservation:
    count: int
    detected: bool
    triggered: bool
    delay_seconds: float


@dataclass
class _State:
    first: float
    count: int


class SessionRisk:
    def __init__(self, threshold: int = 3, window_seconds: float = 60,
                 max_sessions: int = 1000, clock: Callable[[], float] = monotonic) -> None:
        if type(threshold) is not int or threshold < 2:
            raise ValueError("threshold 必须为至少2的整数")
        if (type(window_seconds) not in (int, float) or not math.isfinite(window_seconds)
                or window_seconds <= 0):
            raise ValueError("window_seconds 必须为有限正数")
        if type(max_sessions) is not int or max_sessions < 1:
            raise ValueError("max_sessions 必须为正整数")
        self.threshold, self.window_seconds, self.max_sessions = threshold, window_seconds, max_sessions
        self.clock = clock
        self._states: Dict[str, _State] = {}
        self._lock = Lock()
        self._last_time = float("-inf")

    def observe(self, session_id: str, risky: bool) -> RiskObservation:
        if not isinstance(session_id, str) or not session_id or len(session_id) > 128:
            raise ValueError("需要可信的非空会话标识，最长128字符")
        if type(risky) is not bool:
            raise ValueError("risky 必须为布尔值")
        with self._lock:
            now = self.clock()
            if not math.isfinite(now) or now < self._last_time:
                raise ValueError("风险时钟必须有限且单调")
            self._last_time = now
            # 惰性清理；单次 O(max_sessions)，不创建后台线程。
            expired = [key for key, state in self._states.items()
                       if now - state.first >= self.window_seconds]
            for key in expired:
                del self._states[key]
            if not risky:
                self._states.pop(session_id, None)
                return RiskObservation(0, False, False, 0)
            state = self._states.get(session_id)
            if state is None:
                if len(self._states) >= self.max_sessions:
                    raise OverflowError("活跃风险会话容量已满")
                state = self._states[session_id] = _State(now, 0)
            state.count += 1
            return RiskObservation(state.count, state.count >= self.threshold,
                                   state.count == self.threshold, now - state.first)

    def clear(self, session_id: str) -> None:
        with self._lock:
            self._states.pop(session_id, None)
