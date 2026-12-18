import sys

import numpy as np
from hearing import simplify
from voice import Local

s = Local()
for t in [
    "小鲸小鲸",
    "小鲸小鲸，今天怎么样",
    "让 Codex 检查当前工程",
    "停止操作",
    "不用念了",
    "你好助手",
    "你好助手，看看屏幕",
    "你在吗",
    "简单说",
    "继续",
    "我喜欢音乐",
]:
    a, r = s.synth(dict(kind="localTTS", url=sys.argv[1]), t)
    text = s.recognize(
        dict(kind="localASR", url=sys.argv[2]),
        np.interp(np.arange(0, len(a), r / 16000), np.arange(len(a)), a),
    )
    print(t, text, simplify(text), flush=True)
