"""Window-scoped Windows UI Automation cache and semantic actions.

Read a subtree in one request. Password fields and their children do not
become targets. Never cache editing values. UIA elements stay on their COM
thread and are resolved again after a user decision.
"""

import re
import time
import unicodedata
from dataclasses import dataclass
from typing import Any

import win32gui as gui

INTERACTIVE = {
    "Button",
    "Hyperlink",
    "MenuItem",
    "ListItem",
    "TabItem",
    "CheckBox",
    "RadioButton",
    "ComboBox",
    "TreeItem",
    "SplitButton",
    "DataItem",
    "Edit",
}
ROLES = INTERACTIVE | {"Text", "Document", "Window", "HeaderItem"}
LIMIT = 3000


def spoken_label(s):
    return re.sub(r"\s*[(（]&?[a-zA-Z][)）][:：]?\s*$", "", s).strip()


def key(s):
    text = unicodedata.normalize("NFKC", s).casefold()
    clean = re.sub(r"\s*\(&?[a-z]\)\s*:?$", "", text.strip())
    return re.sub(r"\s+", "", clean.rstrip(":"))


def page_caption(label, title):
    """Recognize a real page caption. A browser may title its error page with the URL."""
    caption = unicodedata.normalize("NFKC", title).strip()
    caption = re.sub(
        r"\s+[-—|]\s+(?:(?:Google )?Chrome|Chromium|Microsoft Edge|(?:Mozilla )?Firefox|Brave|Vivaldi|Opera)(?:\s*[-—|].*)?$",
        "",
        caption,
        flags=re.I,
    ).strip()
    if not caption or re.search(
        r"://|\bwww\.|\b(?:loading|redirecting|connection failed|site can.t be reached|page not found|access denied|error|bad gateway|timed out|unavailable)\b|\b(?:403|404|50[0234])\b|ERR_[A-Z_]+"
        r"|加载中|正在加载|正在载入|載入中|無法|无法|错误|錯誤|打不开|连接失败|重定向中|重新導向|找不到网页|访问被拒绝",
        caption,
        re.I,
    ):
        return False
    # Chromium sometimes leaves just the host or a bare URL on a failed tab.
    if re.fullmatch(
        r"(?:[\w-]+\.)+[a-z]{2,63}(?::\d{1,5})?(?:[/#?]\S*)?\.?", caption, re.I
    ):
        return False
    expected = key(label)
    if not expected or expected not in key(caption):
        return False
    # A short Latin word in another word (e.g. Play in Player) is not evidence.
    if re.fullmatch(r"[a-z0-9]+", expected):
        pattern = (
            r"(?<![a-z0-9])" + r"\s*".join(map(re.escape, expected)) + r"(?![a-z0-9])"
        )
        return bool(re.search(pattern, caption, re.I))
    return True


@dataclass
class Target:
    kind: str
    name: str
    rect: tuple
    element: object
    aid: str = ""

    @property
    def point(self):
        a, b, c, d = self.rect
        return ((a + c) // 2, (b + d) // 2)

    @property
    def signature(self):
        return (self.kind, key(self.name), self.rect, self.aid)


def inspect(h):
    from pywinauto.uia_defines import IUIA

    u: Any = IUIA()
    cache = u.iuia.CreateCacheRequest()
    cache.TreeScope = u.tree_scope["subtree"]
    cache.TreeFilter = u.iuia.ControlViewCondition
    for prop in (30001, 30003, 30005, 30010, 30011, 30019, 30022):
        cache.AddProperty(prop)
    root = u.iuia.ElementFromHandleBuildCache(h, cache)
    queue = [root]
    nodes = []
    left, top, right, bottom = gui.GetWindowRect(h)
    count = 0
    while queue:
        node = queue.pop()
        count += 1
        if count > LIMIT:
            raise ValueError("界面控件过多，改用画面定位。")
        try:
            if node.CachedIsPassword:
                continue
            kids = node.GetCachedChildren()
            if kids:
                if kids.Length > LIMIT:
                    raise ValueError("界面控件过多，改用画面定位。")
                queue.extend(kids.GetElement(i) for i in reversed(range(kids.Length)))
            role = u.known_control_type_ids.get(node.CachedControlType)
            if role not in ROLES or node.CachedIsOffscreen or not node.CachedIsEnabled:
                continue
            rect = node.CachedBoundingRectangle
            a, b, c, d = rect.left, rect.top, rect.right, rect.bottom
            if (
                c - a < 3
                or d - b < 3
                or not (left <= (a + c) // 2 < right and top <= (b + d) // 2 < bottom)
            ):
                continue
            label = (node.CachedName or "").strip()
            if not label or len(label) > 280:
                continue
            nodes.append(
                Target(role, label, (a, b, c, d), node, node.CachedAutomationId or "")
            )
        except ValueError:
            raise
        except Exception:
            continue
    return nodes


def fingerprint(nodes):
    """Digest of the visible structure and content, never editing values."""
    import hashlib

    fields = sorted(
        (n.kind, n.name) for n in nodes if n.kind not in {"Edit", "ComboBox"}
    )
    if not fields:
        return None
    return hashlib.blake2s(repr(fields).encode(), digest_size=16).digest()


def candidates(nodes, name, write=False):
    exact = key(name)
    roles = {"Edit", "ComboBox"} if write else INTERACTIVE - {"Edit"}
    matches = [n for n in nodes if n.kind in roles and key(n.name) == exact]
    if write:
        # A native file chooser exposes a labelled ComboBox containing an
        # Edit with the same automation ID. Count that single field once.
        def wraps_edit(combo):
            l, t, r, b = combo.rect
            return combo.aid and any(
                x.kind == "Edit"
                and x.aid == combo.aid
                and l <= x.point[0] < r
                and t <= x.point[1] < b
                for x in matches
            )

        matches = [x for x in matches if x.kind != "ComboBox" or not wraps_edit(x)]
    return matches


def controls(nodes):
    from core import safe_note

    return [
        [n.kind, n.name[:90]]
        for n in nodes
        if n.kind in INTERACTIVE and safe_note(n.name) and len(n.name) <= 90
    ][:80]


def pattern(target, name):
    from pywinauto.uia_defines import IUIA

    u = IUIA().UIA_dll
    return target.element.GetCurrentPattern(
        getattr(u, "UIA_" + name + "PatternId")
    ).QueryInterface(getattr(u, "IUIAutomation" + name + "Pattern"))


def resolve_pattern(target, write=False):
    if write:
        choices = ("Value",)
    elif target.kind in ("RadioButton", "TabItem", "ListItem", "TreeItem", "DataItem"):
        choices = ("SelectionItem", "Invoke")
    elif target.kind == "CheckBox":
        choices = ("Toggle", "Invoke")
    elif target.kind == "ComboBox":
        choices = ("ExpandCollapse", "Invoke")
    else:
        choices = ("Invoke", "SelectionItem", "Toggle", "ExpandCollapse")
    for k in choices:
        try:
            p = pattern(target, k)
            if p and (not write or not p.CurrentIsReadOnly):
                return k, p
        except Exception:
            pass
    return "", None


def validate(target):
    e = target.element
    r = e.CurrentBoundingRectangle
    if (
        e.CurrentIsPassword
        or not e.CurrentIsEnabled
        or e.CurrentIsOffscreen
        or key(e.CurrentName or "") != key(target.name)
        or (r.left, r.top, r.right, r.bottom) != target.rect
    ):
        raise ValueError("目标控件已经变化，未执行操作。")


def focus(h):
    """Use documented Windows foreground requests and verify the result."""
    if gui.GetForegroundWindow() == h:
        return True
    try:
        gui.SetForegroundWindow(h)
    except Exception:
        pass
    if gui.GetForegroundWindow() != h:
        from pywinauto.uia_defines import IUIA

        try:
            u: Any = IUIA()
            u.iuia.ElementFromHandle(h).SetFocus()
        except Exception:
            pass
    return await_readback(lambda: gui.GetForegroundWindow() == h)


def await_readback(verify):
    # UIA providers may return before their GUI thread processes the action.
    # Retry the check only. Replaying a toggle would revert the user's change.
    for delay in (0, 0.025, 0.055, 0.105, 0.18, 0.25):
        if delay:
            time.sleep(delay)
        try:
            if verify():
                return True
        except Exception:
            return False
    return False


def apply(kind, pattern, value=None):
    if kind == "Value":
        pattern.SetValue(value)
        return await_readback(lambda: pattern.CurrentValue == value)
    if kind == "Invoke":
        pattern.Invoke()
    elif kind == "Toggle":
        before = pattern.CurrentToggleState
        pattern.Toggle()
        return await_readback(lambda: pattern.CurrentToggleState != before)
    elif kind == "SelectionItem":
        pattern.Select()
        return await_readback(lambda: bool(pattern.CurrentIsSelected))
    elif kind == "ExpandCollapse":
        pattern.Expand()
        return await_readback(lambda: pattern.CurrentExpandCollapseState == 1)
    else:
        raise ValueError("此控件不支持后台操作。")
    return False
