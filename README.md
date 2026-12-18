# Vesper

**Windows 桌面语音助手，支持人格化对话、桌面协助与 MCP。**

当前版本：**0.8.1**（预览版）

Vesper 将语音交互、文字对话、TTS、屏幕理解、授权桌面操作和 Agent 协作整合在一个桌面助手中。它可以按角色和上下文决定简短回应、保持安静，或调用已启用的工具。

## 功能

- 按住说话、唤醒词与自由交谈，内置本地语音识别。
- 连接兼容 OpenAI 格式的对话服务，配置 MiniMax、Windows 系统语音或本地 TTS。
- 选择自动朗读，并为长回复设置摘要或完整朗读。
- 查看屏幕内容、标注目标，并在所选权限下操作桌面。
- 通过双向 MCP 连接工具和开发 Agent。
- 设置角色、记忆、主动关怀、主题、语言与悬浮窗。

## 开始使用

1. 从 [Releases](https://github.com/HecateRose/Vesper/releases) 下载已发布的 Windows 安装包，或按 [构建指南](BUILD.md) 从源码构建。
2. 启动后选择对话模型，填写服务商提供的 API Key 并测试。
3. 选择朗读服务和音色。使用 MiniMax 时配置语音合成 API Key 和 Voice ID。
4. 按住麦克风说话，或在对话框中输入文字。自动朗读和悬浮窗都可随时关闭。

> API Key 和模型使用可能产生费用。查看权限设置，并在共享屏幕前收起敏感内容。

## 文档

- 完整使用手册位于应用内「使用手册」页面。
- [桌面操作说明](CONTROL_08.md)
- [验证记录](VERIFICATION.md)
- [构建指南](BUILD.md)
- [依赖与许可证](THIRD_PARTY.md)
- [后续路线](ROADMAP.md)

## 参与项目

受个人可用额度限制，我不会快速迭代 Vesper，但会定期更新。欢迎提交 [Issue](https://github.com/HecateRose/Vesper/issues) 反馈问题或建议，也欢迎提交 [Pull Request](https://github.com/HecateRose/Vesper/pulls)。

## 许可证

本项目采用 [MIT License](LICENSE)。第三方组件及素材遵循各自许可证。
