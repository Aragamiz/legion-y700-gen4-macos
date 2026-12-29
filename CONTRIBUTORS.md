<!-- AUTO-GENERATED from config/contributors.toml by scripts/update_contributors.py. Do not edit manually. -->

# Contributors / 贡献者荣誉墙

感谢每一位为 **联想拯救者 Y700 四代（`TB322FC` / `elden`）原生 macOS** 贡献代码、实机验证、机型体检与文档的同学！  
Thank you to everyone contributing code, real-hardware verification, device dossiers, and documentation!

> 💡 **如何上墙留名 / How to Get Listed**  
> 无论是提交代码 PR、在 [Spec 任务看板](https://github.com/users/chenyuhao0628/projects/1) 认领并完成实机验证（如 TF 卡压测、DP 音频测试、安装器实测），还是提交 12+256 / 16+1TB / 跨代只读体检报告与文档改进，都可以留名！  
> 维护者在对应 Issue / PR 评论 `/credit @用户名 <角色> <贡献简述>` 即可自动更新本页；也欢迎直接提 PR 编辑 [`config/contributors.toml`](config/contributors.toml) 并运行 `python3 scripts/update_contributors.py`。

### 贡献徽章说明 / Role Legend

💻 `code`（代码与驱动 / Code） · 🧪 `hw-test`（实机验证 / HW Test） · 🔍 `dossier`（机型体检 / Dossier） · 📖 `docs`（文档向导 / Docs） · 🛡️ `security`（安全门禁 / Security）

---

## Hall of Fame / 社区贡献名录

| 头像 | 贡献者 / Contributor | 贡献类型 / Roles | 代表贡献 / Highlights |
| :---: | --- | --- | --- |
| <a href="https://github.com/chenyuhao0628"><img src="https://github.com/chenyuhao0628.png?size=64" width="40" height="40" alt="@chenyuhao0628" /></a> | [@chenyuhao0628](https://github.com/chenyuhao0628) | 💻 `code` 🧪 `hw-test` 🔍 `dossier` 📖 `docs` 🛡️ `security` | 项目发起人与 TB322FC 原生 macOS 主维护者 / Project creator & TB322FC bare-metal macOS maintainer |
| <a href="https://github.com/MeowLynxSea"><img src="https://github.com/MeowLynxSea.png?size=64" width="40" height="40" alt="@MeowLynxSea" /></a> | [@MeowLynxSea](https://github.com/MeowLynxSea) | 💻 `code` 🧪 `hw-test` | 引入实验性 Hexagon NPU 加速、HVX 量化矩阵计算与 GPU/HVX/HMX 异构调度 ([#23](https://github.com/chenyuhao0628/legion-y700-gen4-macos/issues/23))<br/>同步上游 v1.0.1 TurnipMetal 并修复纹理缓冲崩溃、顶点偏移与大型着色器编译内存问题 ([#33](https://github.com/chenyuhao0628/legion-y700-gen4-macos/issues/33))<br/>修复触控键盘自动显隐、连续管理员授权卡死及息屏唤醒重复锁屏/黑屏问题 ([#20](https://github.com/chenyuhao0628/legion-y700-gen4-macos/issues/20)) |
| <a href="https://github.com/YueZh-Sec"><img src="https://github.com/YueZh-Sec.png?size=64" width="40" height="40" alt="@YueZh-Sec" /></a> | [@YueZh-Sec](https://github.com/YueZh-Sec) | 💻 `code` 🧪 `hw-test` | 适配 iDroid 着色器预热/预加载、EldenPad 速度调节与软键盘加固 ([#26](https://github.com/chenyuhao0628/legion-y700-gen4-macos/issues/26))<br/>修复 250% HiDPI UBWC 5.0 缺口、WindowServer/DPU 刷新率同步与着色器崩溃隔离 ([#18](https://github.com/chenyuhao0628/legion-y700-gen4-macos/issues/18))<br/>对齐 AW86937/AP501U/AW88461/NT36536 原厂固件参数及 macOS 4K FAT32 ESP 组装修复 ([#12](https://github.com/chenyuhao0628/legion-y700-gen4-macos/issues/12)) |
| <a href="https://github.com/John962-65"><img src="https://github.com/John962-65.png?size=64" width="40" height="40" alt="@John962-65" /></a> | [@John962-65](https://github.com/John962-65) | 💻 `code` | 优化 WCN7861 蓝牙 HCI 等待并保留休眠前接收数据 ([#28](https://github.com/chenyuhao0628/legion-y700-gen4-macos/issues/28))<br/>加固安装器逐阶段系统盘元数据校验，写入不完整时安全中止 ([#29](https://github.com/chenyuhao0628/legion-y700-gen4-macos/issues/29)) |
| <a href="https://github.com/NANYUA"><img src="https://github.com/NANYUA.png?size=64" width="40" height="40" alt="@NANYUA" /></a> | [@NANYUA](https://github.com/NANYUA) | 💻 `code` | 移植 SDCC2 内置 microSD 卡槽读写与介质恢复补丁至 Elden v1.0.0 ([#19](https://github.com/chenyuhao0628/legion-y700-gen4-macos/issues/19)) |

---

## Code Committers / 代码提交者自动墙

<a href="https://github.com/chenyuhao0628/legion-y700-gen4-macos/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=chenyuhao0628/legion-y700-gen4-macos" alt="GitHub code contributors" />
</a>

<sub>以上名录由 [`config/contributors.toml`](config/contributors.toml) 通过 [`scripts/update_contributors.py`](scripts/update_contributors.py) 自动生成。</sub>
