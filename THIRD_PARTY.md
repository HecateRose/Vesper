# Vesper 组件与来源

- Freefall v0.2.0，提交 e92774592e0f7502c630040acdf3fe2df6da1872，https://github.com/walidboulanouar/freefall 。采用 MIT 许可的 Python 命令解析、坐标映射和 Win32 输入模块子集。源码许可证位于 engine/freefall/LICENSE，发行包位于 licenses/Freefall.txt。桌面捕获、授权和窗口检查由 Vesper 实现。
- 0.8 新增 Freefall 提交 8fc22dd0255aebf05d1aa777dd2920ebdcdd472a 的 brain/stream_guard.py 和 providers/base.py 中的 Delta，合并到 engine/freefall/stream_guard.py，沿用上面的 MIT 许可。Windows UIA 模式、目标解析、变化帧、语音停顿预识别与实时通道参考同一提交，Vesper 在自己的进程和授权模型中实现。
- dsh-cosplay 蓝色大肥鱼可选角色卡，Copyright (c) 2026 ZelinW1，MIT。Vesper 改编了该角色卡的简短人格描述。该部分沿用 MIT 许可，版权归属见本条，许可条款全文见随项目与发行包提供的 LICENSE。
- 依赖以 src-tauri/Cargo.lock、package-lock.json 与 requirements.txt 为准。发行包 licenses 目录汇集所用发行物提供的许可文本和构建清单，也可能包含仅在构建期使用的工具。
- Microsoft WebView2 Loader 随 Windows 发行包提供。WebView2 Runtime 由微软提供，使用时受其许可约束。
- 内置中文识别来自 https://huggingface.co/csukuangfj/sherpa-onnx-paraformer-zh-2024-03-09 上的 int8 ONNX 转换文件和词表（版本 906992d326ebf0c5171cde675aa0902be9e5bc6c），原始模型 https://modelscope.cn/models/iic/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8358-tensorflow1 ，Apache License 2.0，见 licenses/ASR-LICENSE.txt。预训练语音识别权重未修改。
- 英语识别使用 Apache License 2.0 的 https://huggingface.co/csukuangfj/sherpa-onnx-zipformer-ctc-en-2023-10-02 （版本 8e701d9a182a8e54d79078351485f187989de40b）原始 int8 权重与词表，见 licenses/ASR-LICENSE.txt。
- 繁体界面转换使用 opencc-js 1.4.2。代码、字典与第三方许可见 licenses/OpenCC-*。
- 本地朗读权重由用户提供，须遵循对应模型的授权条款。各云服务费用及数据处理以用户账号协议为准。