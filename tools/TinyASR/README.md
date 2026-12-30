# TinyASR 本机语音识别

[EldenKeyboard](../EldenKeyboard) 在「键盘设置 → 快捷键」里选择「TinyASR · 本机」。[EldenVoice](../EldenVoice) 在「语音设置」里选择「TinyASR」，下载完成后点「保存并使用」。两个应用共享语音包，分别保存语音引擎、语言和快捷键。初次安装保留豆包入口。

- **推荐下载中英文**。点「下载中英文」获取简繁中文包、英俄乌包、Silero VAD 和 TinyLID，合计约 76 MB，解压后约 95 MB。默认由 TinyLID 为整段录音选择简体中文或英语。需要繁体中文或只说一种语言时，可固定「识别语言」。
- **其他语言**。从「更多语言」里选语言，点下载，完成后在「识别语言」切换。多语言包只需下载一次，选定一种语言只需要对应包和共享的 VAD。可取消下载，已完成的包会保留。文件损坏时可重新下载。
- **使用**。开启应用的辅助功能权限。第一次按住会请求麦克风访问，授权后请点回目标输入框并重新按住。看到录音提示再说话，松开后识别并插入。一次最长 120 秒。滑出取消，目标输入框切换、进入安全输入、锁屏或隐藏时放弃本次输入。
- **隐私**。模型由用户主动下载。录音保存在内存中，松开后本地处理，不上传音频，不写入剪贴板。自动模式每段只识别一种语言。没有网络时可继续用已下载的模型。

## 运行时和模型来源

使用 [dkaraush/tinyasr](https://github.com/dkaraush/tinyasr/tree/c2e03f26442ab2e4b9e14c3919a85eede2f86d84) 的 Rust 静态库与 C 接口。上游 [LICENSE](https://github.com/dkaraush/tinyasr/blob/c2e03f26442ab2e4b9e14c3919a85eede2f86d84/LICENSE) 随应用提供。语音检测使用 [Silero VAD](https://github.com/snakers4/silero-vad)。乌兹别克语模型由上游与 [kotib.ai](https://kotib.ai/) 合作训练。

目录对应上游 web/index.html 的 37 个模型，合计 94 个语言、方言或书写选项。孟加拉语选用独立模型。优先访问网页版同源的 GitHub Pages，失败时尝试固定提交的原始文件。解压后按文件长度和 SHA-256 校验，原子写入下列版本目录，识别时再次校验。

```
~/Library/Application Support/Elden/TinyASR/c2e03f26/
```

## 构建与测试

在 Apple 芯片 Mac 上使用 Xcode 与 macOS 26 或更高版本 SDK，安装支持 Rust 2024 的 Cargo 和 Rust。首次构建从 GitHub 拉取固定提交的源码与头文件，后续复用本地构建缓存。应用内不打包语音模型，运行时无需 Rust。

```sh
bash tools/EldenKeyboard/build_elden_keyboard.sh
bash tools/EldenVoice/build_elden_voice.sh
bash tools/TinyASR/tests/run.sh
# 可选，下载推荐包到临时目录，使用系统合成语音验证手动和自动选语
bash tools/TinyASR/tests/run.sh --network
# 可选，指定上游 models 目录，逐一验证所有选项可加载，并测试中英文识别
TINYASR_MODELS=/path/to/tinyasr/models bash tools/TinyASR/tests/run.sh
```

以上测试不打开麦克风。实机验收还需要检查麦克风路由、首次授权、悬浮窗手势、输入框切换及不同应用里的文字上屏。
