# Tomato-Novel-Downloader — Web API 与二进制获取参考

本说明基于对 Rust 二进制 `TomatoNovelDownloader` 的反向工程（实测版本 v2.4.13；
仓库：`zhongbai2333/Tomato-Novel-Downloader`）。该二进制内置一个 **axum** HTTP
服务。本文档是 `SKILL.md` 的详细补充。

---

## 1. 二进制获取

下载脚本 `scripts/download_book.sh` 按以下顺序定位二进制：

1. `$TND_BINARY`（显式环境变量覆盖）。
2. `<skill>/scripts/bin/tnd`（之前下载后缓存）。
3. `~/.workbuddy-ai/skills/tomato-novel-renamer/bin/tnd`。
4. 否则**从 GitHub Releases 按当前系统/架构拉取**。

### 平台 → 资源名（发布包命名规律）
| 系统 (`uname -s`) | 架构 (`uname -m`) | 资源名（标签 `vX.Y.Z`） |
|---|---|---|
| Darwin | arm64 | `TomatoNovelDownloader-macOS_arm64-vX.Y.Z` |
| Darwin | amd64/x86_64 | `TomatoNovelDownloader-macOS_amd64-vX.Y.Z` |
| Linux | arm64 | `TomatoNovelDownloader-Linux_arm64-vX.Y.Z` |
| Linux | amd64 | `TomatoNovelDownloader-Linux_amd64-vX.Y.Z` |
| Windows (MINGW/CYGWIN/MSYS) | arm64 | `TomatoNovelDownloader-Windows_arm64-vX.Y.Z` (`.zip`) |
| Windows | amd64 | `TomatoNovelDownloader-Windows_amd64-vX.Y.Z` (`.zip`) |

- 版本：`TND_VERSION` 环境变量（默认 `latest`，通过
  `releases/latest` 重定向地址解析成 `vX.Y.Z`；硬性兜底 `v2.4.13`）。
- 下载地址：
  `https://github.com/zhongbai2333/Tomato-Novel-Downloader/releases/download/<tag>/<asset>`
- 若网络不可用，脚本会报错并明确提示用户设置 `TND_BINARY` 指向本地二进制。

### 启动参数
```
TomatoNovelDownloader --server --data-dir <dir> --password <pw>
```
- 监听 `127.0.0.1:18423`。
- `--password` **必填**，登录时发送（脚本默认用 `tomato123`；可用 `TND_PASSWORD` 覆盖）。
- `--data-dir` 是 EPUB 与任务状态的写入目录。

---

## 2. 接口

### `POST /api/login`
- 请求体：`{"password":"<pw>"}`
- 返回 `tomato_session` cookie。用 cookie jar 保存（`curl -c` 登录时，`curl -b` 后续每次调用）。

### `POST /api/jobs`
- 请求体：`{"book_id":"<id>","range_start":null,"range_end":null}`
- 返回 `{ ..., "id":"<jobid>" }`。
- `book_id` 即番茄小说链接末尾的数字：
  `https://fanqienovel.com/page/<book_id>`。

### `GET /api/jobs?id=<jobid>`
- 返回 `{ "items": [ { "state", "message", "book_name_options",
  "format_options" } ] }`。
- `state` ∈ `pending | downloading | done | failed | canceled`。
- 当 `book_name_options` / `format_options` **非空**时，任务会暂停，直到你提交一次选择
  （见下），然后继续轮询。

### `POST /api/jobs/<jobid>/book_name`
- 请求体：`{"value":null}` —— `null` 表示采用默认 / 第一个选项。
- （如果用户想要自定义书名，也可以发送具体选项代替 `null`。）

### `POST /api/jobs/<jobid>/format`
- 请求体：`{"value":null}` —— `null` 表示采用默认格式。

---

## 3. 关键运行规则

- **同一时间只能有一个活动任务。** 在第一个任务结束前不要创建第二个。
- **沙箱会在 agent 回合之间回收长时间后台进程。** 绝不要让服务跨回合存活。
  `scripts/download_book.sh` 在「同一条 Bash 命令内」完成启动服务 → 登录 → 创建并轮询
  任务 → 关闭服务。如果你把流程拆到多条命令里，端口会失效（`curl` 返回 `000` /
  连接被拒）。
- **EPUB 位置**：落在 `--data-dir` 下（通常是 `<data-dir>/<book_id>/...`）。用
  `find <data-dir> -iname '*.epub' -newermt '-30 minutes'` 定位。
- **章节顺序**：由 OPF 的 `spine`（`OEBPS/content.opf`）决定，**不是**按文件名排序。
  务必用 `scripts/extract_epub.py` 抽取，它会读取 spine。

---

## 4. 轮询循环（脚本中的实现）
```
for i in 1..290:
    J = GET /api/jobs?id=<jobid>
    if J.items[0].book_name_options: POST .../book_name {"value":null}
    if J.items[0].format_options:    POST .../format    {"value":null}
    if state in (done, failed, canceled): break
    sleep 2
```
约 380 章的书通常远在 ~10 分钟预算内即可完成。

---

## 5. 排错

| 现象 | 原因 | 解决办法 |
|---|---|---|
| `curl` 返回 `000` / 连接被拒 | 服务在回合间被回收 | 把整个流程放进一条命令（用脚本） |
| `state=failed` | book_id 错 / 书已下架 / 被限流 | 核对链接末尾 id；稍后重试 |
| 任务一直卡住 | 没提交 `book_name_options`/`format_options` | 确保循环对两者都 `POST {"value":null}` |
| 找不到 `.epub` | data-dir 路径不同 | 把 `find` 范围扩大到 `$HOME`；查看 `server.log` |
| GitHub 拉取失败（离线） | 无网络 | `export TND_BINARY=/path/to/TomatoNovelDownloader` 后重跑 |
| GitHub API 限流 | 未鉴权的 API 调用 | 脚本用的是 HTML `releases/latest` 重定向而非 API；若仍受限，固定 `TND_VERSION` |

---

## 6. Data-dir 目录结构（典型）
```
<data-dir>/
  server state / cache
  <book_id>/
    ... 
    <BookName>.epub        # 下载完成
```
`extract_epub.py` 用到的 EPUB 内部结构：
```
META-INF/container.xml   -> 指向 OPF
OEBPS/content.opf        -> manifest + spine（章节顺序）
OEBPS/*.xhtml            -> 章节；标题在 <h1>/<title>
```
