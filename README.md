# 雪缪代理 SnowMiu（Clash Verge 界面复刻版，非官方）

按 Clash Verge Rev 界面一比一复刻的 Windows 桌面代理客户端：
PySide6 界面 + Mihomo（Clash.Meta）核心。布局、文案、配色对标
Clash Verge Rev（参照其官方仓库 docs/preview 截图与公开教程截图），
图标为 Qt 手绘几何图形，未复制官方源码与图标素材；本项目与
Clash Verge Rev 官方无关。

默认皮肤是主人 SkillManager 的冬日主题（冬日壁纸 + 玻璃拟态卡片），
设置里可切回 Clash Verge 原版浅色 / 深色。

![首页（冬日主题）](docs/v2-theme-home.png)
![代理页（原版浅色）](docs/v2-proxy.png)

## 功能（v0.2.3）

八个页面，与 Clash Verge Rev 侧栏一致：首页 / 代理 / 订阅 / 连接 /
规则 / 日志 / 测试 / 设置。

- **首页**：订阅、当前节点、网络设置（系统代理 / 虚拟网卡模式）、
  代理模式（规则 / 全局 / 直连）、流量统计曲线、IP 信息、网站测试、
  订阅信息卡片；侧栏底部上传/下载速率与内存。
- **代理**：代理组卡片（Selector / URLTest / Fallback 标签、当前节点、
  展开/收起、组测速），节点卡两列网格（名称、协议/UDP 标签、延迟
  绿/黄/红、选中高亮），全局模式平铺全部节点，搜索/排序/只看可用。
- **订阅**：顶部订阅文件链接输入 + 粘贴 + 导入/新建，订阅卡片
  （名称、打码链接、更新时间、流量进度、到期日、左蓝条），右键
  更新/编辑信息/删除，全局扩展覆写配置 / 全局扩展脚本卡片。
  支持 Clash YAML 链接与本地文件；base64 订阅识别后提示切换格式。
- **连接**：主机 / 规则 / 链路 / 速度 / 上传 / 下载表格，关闭全部。
- **规则**：订阅 rules 列表（# / 类型 / 内容 / 策略）+ 搜索。
- **日志**：应用与核心输出，日志等级切换，订阅链接打码。
- **测试**：常用网站卡片，核心运行时走当前节点测延迟，未运行时
  本机 TCP 粗测。
- **设置**：系统设置（虚拟网卡、系统代理、开机自启、静默启动）、
  Clash 设置（局域网、DNS 覆写、IPv6、统一延迟、日志等级、端口
  7897、内核启停）、Verge 基础设置（语言、主题模式、托盘、启动页）、
  Verge 高级设置（外部控制端口/密钥、核心路径、关于）。

主题模式三选一：**冬日主题**（默认，SkillManager 皮肤：冬日壁纸、
遮罩 0%、沉浸、卡片玻璃 40%、流体卡片 44%，壁纸来自主人自己的
Wangpig777/SkillManager 仓库 public/winter.jpg）、**浅色**
（Clash Verge 原版 #007AFF / #F5F5F5）、**深色**（#0A84FF / #2E303D）。

虚拟网卡开关会把 `tun.enable` 写进运行配置并重载核心；真正接管
流量需要以管理员身份运行核心或安装服务模式，界面会明确提示，
不会假装已生效。

核心对接 Mihomo external-controller REST API（模式、选节点、测速、
连接、配置重载）。找不到核心时首页横幅提示，订阅导入和节点浏览
照常可用。

## 快速开始（Windows）

1. 解压本项目，双击 `build.bat`（需要 Python 3.10+，勾选 Add to PATH）。
   脚本建虚拟环境、装依赖、跑单测，再 PyInstaller 打包到
   `dist\SnowMiu\SnowMiu.exe`。
2. 下载核心：官方仓库
   [MetaCubeX/mihomo releases](https://github.com/MetaCubeX/mihomo/releases)
   Windows amd64 构建，改名为 `mihomo.exe` 放进
   `dist\SnowMiu\core\`。本应用不自动下载核心。
3. 双击 exe →「订阅」粘贴链接导入 →「代理」选节点 →
   「设置 → Clash 内核」启动核心 → 首页打开「系统代理」。

系统代理写 Windows Internet Settings 注册表，关闭/退出时恢复原值。
默认混合端口 7897（与 Clash Verge Rev 一致）。

## 从源码运行（开发）

```bat
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
set PYTHONPATH=src
python -m clash_clone
```

## 测试

```bat
python -m unittest discover -s tests -v   :: 核心逻辑单测（18 个）
python tests\windows_e2e_smoke.py          :: Windows 真机 GUI 冒烟
```

无头界面冒烟（八页截图，主题 light/dark/skillmanager）：

```bash
QT_QPA_PLATFORM=offscreen python tests/offscreen_smoke.py docs light v2
QT_QPA_PLATFORM=offscreen python tests/offscreen_smoke.py docs skillmanager v2-theme
```

界面与参照截图的逐项对照见 `docs/ui-compare.md`。

## 数据与隐私

- 设置、订阅原文、运行配置在 `%APPDATA%\AuroraProxy\`
  （改名前的数据目录，保留兼容已有设置；`CLASH_CLONE_DATA_DIR` 可覆盖）。
- 订阅链接与节点密钥只存本机，不进日志明文（打码显示）。
- 控制接口只监听 127.0.0.1，可加密钥。

## 项目结构

```
clash-clone/
├─ build.bat / clashclone.spec   Windows 打包（收集 Qt 平台插件+壁纸）
├─ core/README.txt               mihomo.exe 放置说明
├─ src/clash_clone/
│  ├─ main_window.py   八页 UI（Clash Verge 复刻布局）
│  ├─ icons.py         Qt 手绘图标
│  ├─ theme.py         冬日/浅色/深色三套主题
│  ├─ assets/winter.jpg 冬日壁纸（SkillManager）
│  ├─ subscription.py  订阅拉取/解析/规则/打码
│  ├─ config_builder.py 配置合并（含 tun）
│  ├─ controller.py    Mihomo 控制接口客户端
│  ├─ core_manager.py  核心启停
│  ├─ system_proxy.py  Windows 系统代理
│  ├─ storage.py       本地设置
│  └─ workers.py       QThread 后台任务
├─ tests/              单测 + 无头冒烟 + Windows E2E
└─ docs/               v2-*.png 浅色截图、v2-theme-*.png 冬日截图、ui-compare.md
```

## 已知限制

- TUN 需管理员/服务模式（见上）；无托盘图标；开机自启/静默启动
  仅保存设置，未写注册表；扩展覆写/脚本卡片暂不可编辑。
- base64 节点列表订阅只识别提示，不转换。
- Windows 真机打包、系统代理与真核心连通需在 Windows 上验证。
