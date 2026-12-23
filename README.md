# lanxin-tip

<img src="assets/desktop-bot-512.png" width="96" alt="桌面小助手">

面向 Linux 桌面研发团队的蓝信群机器人。通过 6 个 systemd 用户定时器发送 AI 早报、喝水、周报和周会提醒。内置 15 个公开订阅源。凭据和发送记录只保存在部署主机上。

## Debian 包安装

在 Debian、ScaleOS 等运行 systemd 的系统上，使用以下命令安装软件包。默认版本为 0.1.0。

```bash
sudo apt install ./lanxin-tip_0.1.0_all.deb
lanxin-tip --check
lanxin-tip
```

最后两条命令由运行机器人的普通用户执行。系统包提供 `/usr/bin/lanxin-tip` 和 `/usr/share/lanxin-tip/`，不自动读取用户密钥或启用群发。首次配置会提示输入凭据。升级系统包后，使用原账号再运行一次 `lanxin-tip` 同步用户任务。已安装后可用 `man lanxin-tip` 查看选项。

卸载时先以运行机器人的账号执行 `lanxin-tip --uninstall`，再执行 `sudo apt remove lanxin-tip`。系统包卸载不会清理用户主目录中的任务、配置或历史。使用包安装时，命令行选项与下文的 `./install.sh` 一致。默认订阅和消息时间表在 `/usr/share/lanxin-tip/config/`，请勿直接修改包管理器维护的文件。如需更改时间表，使用可编辑的源码目录并执行其中的安装脚本。

### 从源代码构建 Debian 包

安装 `build-essential dpkg-dev debhelper python3 tzdata`，用普通用户在源代码根目录执行以下命令。测试使用临时目录和模拟的群接口。

```bash
dpkg-checkbuilddeps
dpkg-buildpackage -us -uc
```

构建结果位于源码的上一级目录。使用本地原生包格式 `3.0 (native)`，不需要单独的上游源码包。

## 源码一键安装

在目标 Linux 设备上解压，**使用普通用户**在项目目录执行以下命令。

```bash
./install.sh
```

1. 首次部署时按提示粘贴同一个蓝信机器人的 Webhook 地址和加签密钥，终端不回显。在蓝信里开启「加签」和自定义关键词「提醒」。详见[凭据配置](config/credentials.example.md)。
2. 安装器检查系统环境，生成服务，启用 6 个定时器，并通过 loginctl 开启 Linger，让当前用户无需登录桌面即可运行。部分发行版会弹出系统授权窗口。
3. 安装完成后查看终端输出的下次执行时间。全新安装跳过安装前的时段，不主动发测试消息。**同一个群请只在一台主机启用这套任务**，不同主机不共享去重记录。

如果从压缩包开始，可在压缩包所在目录运行以下命令。

```bash
tar -xzf lanxin-tip.tar.gz
cd lanxin-tip
./install.sh
```

### 系统条件

- Linux、systemd 用户会话、systemctl、systemd-analyze、loginctl、系统 CA 证书以及 Asia/Shanghai 时区数据。使用默认的用户配置目录 `~/.config/systemd/user`。
- `/usr/bin/python3` 3.9 或更高版本。只使用标准库，不需 pip。Debian 系缺依赖时可执行 `sudo apt install python3 systemd tzdata ca-certificates`。请勿用 sudo 执行安装脚本。
- 可选的 Codex CLI 需要能在同一用户下运行 `codex exec`，并已完成模型提供商配置。安装器自动发现当前 PATH 中的 Codex 和 Node。若之后再安装或迁移 Codex，请重跑安装脚本。登录状态和 API 凭据不随项目转移。
- 若 `systemctl --user` 无法连接总线，请在目标用户的正常登录会话中运行。若系统拒绝 Linger，可请管理员执行 `sudo loginctl enable-linger "$USER"` 后重试，或使用 `./install.sh --login-only` 保留当前 Linger 设置。后者不保证未登录时运行。

### 安装选项

| 命令 | 用途 |
|---|---|
| `./install.sh --check` | 检查用户会话、源代码、定时器、时间配置和同名冲突。不会安装或群发 |
| `./install.sh --credentials-dir "$HOME/.private/lanxin"` | 从项目外的目录读取 webhook 和 secret 两个文件，支持自动化安装和更换凭据 |
| `./install.sh` | 安装或升级，复用已有凭据，保留历史记录和订阅 |
| `./uninstall.sh` | 停用并删除本项目管理的任务和程序，保留配置、密钥、历史和用户 Linger 设置 |

安装器可识别本机旧版 `~/.config/lanxin-weekly/` 及其同名定时器。升级时将凭据保存到 `~/.config/lanxin-tip/`，保留旧文件。已存在的同名旧任务由新版本接管，卸载不会自动恢复旧任务。移机前先在旧主机停掉这套定时器，确认没有发送服务正在执行，再在新主机安装。

## 默认计划

以下时间均为北京时间，补发不包含截止时刻。

| 时间 | 内容 | 补发截止 |
|---|---|---|
| 每天 08:45 | 获取资讯并生成草稿 | 09:00，之后由发布任务按需采集 |
| 每天 09:00 | 【提醒】AI 桌面开发早报 | 12:00 |
| 每天 10:30 | 【提醒】别忘记喝水 | 15:30 |
| 每天 15:30 | 【提醒】别忘记喝水 | 当天结束 |
| 周三 10:00 | 【提醒】今天别忘记写周报 | 当天结束 |
| 周三 17:00 | 【提醒】别忘记今晚开周会 | 当天结束 |

修改 [config/schedule.json](config/schedule.json) 后重新执行 `./install.sh`。保留六个任务名，time 是开始时间，until 是当天的截止时间，weekday 为 null 表示每天，0 至 6 依次表示周一至周日。普通消息必须含有“提醒”，早报的 message 保持 null。修改喝水时间时同步检查上下午的窗口是否重叠。

所有定时器均有 Persistent=true 和 OnStartupSec=90s。停机期间错过的任务在定时器恢复时检查，用户管理器启动 90 秒后再检查一次。按日期、任务、发送成功记录和文件锁去重。不跨天补发。开机前需确保主目录可访问。

建立连接前网络不可用或所有订阅均失败时，任务以状态码 75 退出，systemd 每 90 秒重试，过期后停止。发送后没有收到确定结果时请先核对群消息。若蓝信已接受消息但设备在本地记账前掉电，重启仍可能重复送达。

## AI 早报与预览

早报从 [订阅列表](config/feeds.tsv) 抓取近 48 小时的信息，优先近 24 小时，按桌面智能体、桌面系统、端侧推理、大模型、工具调用分类。每期最多 5 条，每个来源最多 1 条。按链接和规范化标题对最近 7 天去重。相同事件不同报道仍可能重复。

Codex 只接收公开标题、摘要片段、来源和分类，负责生成中文摘要和一条研发建议。程序按条目编号配回原文链接。模型调用可能消耗 API 额度，结论应以原文为准。无 Codex、超时或输出不能通过校验时自动降级为标题版。无新增条目时发送简短说明。

在项目目录运行以下命令可查看真实早报预览，不会向群里发消息。

```bash
/usr/bin/python3 -I src/brief.py preview
```

首次安装会将订阅复制到 `~/.config/lanxin-tip/feeds.tsv`。安装后直接修改该文件即可生效。每行包含来源名和 HTTPS 订阅地址，中间用空格分隔。仅使用可信的公开订阅，不要设置内部或带凭据的地址。

## 运维与验证

```bash
# 查看各任务的下次执行时间
systemctl --user list-timers --all 'lanxin-*'

# 查看今天的运行结果
journalctl --user -u 'lanxin-*' --since today --no-pager

# 查看开机运行状态
loginctl show-user "$USER" -p Linger

# 离线测试，使用临时主目录、模拟系统服务和模拟群接口
./tests/run.sh
```

定时器的 LAST 表示上次检查时间。日志里 Lanxin accepted message 表示蓝信接口确认接收。若提示 59002，请核对加签、关键词、系统时间和机器人额外启用的安全条件。

| 位置 | 内容 |
|---|---|
| `src/` | 发送、调度、早报生成程序 |
| `systemd/` | 生成用户级服务和定时器的模板 |
| `assets/` | 机器人头像，两种 PNG 尺寸和 SVG 源文件，可手动上传到蓝信 |
| `~/.local/share/lanxin-tip/` | 已安装的运行程序和时间表，可独立于源码目录运行 |
| `~/.config/lanxin-tip/` | 权限 700 的配置目录，凭据文件权限 600 |
| `~/.local/state/lanxin-reminders/` | 普通提醒的发送记录、任务生效时间和锁 |
| `~/.local/state/lanxin-brief/` | 早报草稿、历史和锁 |

请仅分发源码包，不要将用户配置、Codex 账号、发送记录或真实 Webhook 加入项目。
