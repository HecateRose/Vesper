import sys

import numpy as np
from voice import Local

s = Local()
a, r = s.synth(dict(kind="localTTS", url=sys.argv[1]), "你好，今天的测试已经完成。")
print(r, len(a), max(a))
text = s.recognize(
    dict(kind="localASR", url=sys.argv[2]),
    np.interp(np.arange(0, len(a), r / 16000), np.arange(len(a)), a),
)
print(text)
assert "测试" in text
