# tomato-novel-renamer

一个 [WorkBuddy](https://www.workbuddy.cn) 技能（skill），用于**下载任意一本番茄小说，并按逻辑改写攻受（两位主角）的姓名**，输出一份章节顺序正确的 TXT。

它是**通用**的——随便给一本番茄小说链接，再提供两位主角的旧名/新名即可，不绑定任何特定书目。

给它「链接 + 两位主角的旧/新名」，**或者直接发一份已经下好的小说文档（.txt / .epub）**，它会：

1. 通过 Tomato-Novel-Downloader 的 Web API 把书下载成 EPUB。
2. 抽取纯文本，保持正确的章节顺序（保留章节标题）。
3. 按逻辑改写两位主角——全名、昵称、所有同姓亲属与头衔称呼，以及可选的 CP 名。
4. 不动无关的「路人 NPC」和普通词。
5. 输出一份校验过的 TXT。

## 安装

把本文件夹复制到 WorkBuddy 的技能目录：

```bash
# 用户级（每个工作区都可用）
cp -r tomato-novel-renamer ~/.workbuddy-ai/skills/

# 或项目级（跟随仓库共享）
cp -r tomato-novel-renamer .workbuddy/skills/
```

WorkBuddy 在下次加载时自动识别 `SKILL.md`。

## 怎么用（在聊天里）

直接用自然语言描述任务即可，例如：

> 下载这本小说 `<fanqienovel URL>`，攻 `<旧全名>` → `<新全名>`，受 `<旧全名>` →
> `<新全名>`，按逻辑把两家亲属和称呼都改好，转成 txt。

可选的补充：角色的**昵称**、一个 **CP 名**，以及任何**需要保留的同姓 NPC**（这样它们不会被改名）。技能会自动下载、改名，并把 TXT 交给你。

## 怎么用（手动）

`<book_id>` 是番茄小说链接末尾的数字
（`https://fanqienovel.com/page/<book_id>`）。

```bash
# 1. 下载（会打印 .epub 的路径）
bash scripts/download_book.sh <book_id> ./work

# 2. 抽取文本（保持章节顺序）
python3 scripts/extract_epub.py ./work/<book>.epub ./work/full_text.txt

# 3. （可选）扫描所有「旧姓+后缀」形式，确认哪些要保留
python3 scripts/discover_names.py --text ./work/full_text.txt \
    --gong-old <旧全名> --shou-old <旧全名> --out ./work/discover.json

# 4. 改名（常见情况：用内建词表自动区分 亲属/头衔 vs 路人NPC）
python3 scripts/rename_novel.py --text ./work/full_text.txt --out ./work/renamed.txt \
    --auto --gong-old <旧全名> --gong-new <新全名> \
    --shou-old <旧全名> --shou-new <新全名> \
    --nick <旧昵称>:<新昵称> --cp <旧CP>:<新CP> --keep <旧姓>教官 <旧姓>队

# 5. 交付 ./work/renamed.txt
```

需要**完全控制**时（例如有具体名字的家属，如 `<旧姓><家属名>`），写一个
`mapping.json` 并用 `--config mapping.json` 运行。字段说明与内建词表见
`references/rename_guide.md`。

## 直接发文档（跳过下载）

如果你手里已经有一份小说文件，不想再走下载步骤，直接把文件发给我即可。支持：

- `.txt` / `.md`：直接当作正文改名。
- `.epub`：脚本会自动解包、按章节顺序抽成文本再改名（无需手动先转 txt）。

命令上就是跳过「下载」那一步，把文件用 `--doc` 交给改名引擎：

```bash
# .txt / .md：直接改名
python3 scripts/rename_novel.py --doc ./book.txt --out ./work/renamed.txt --auto \
    --gong-old <旧全名> --gong-new <新全名> \
    --shou-old <旧全名> --shou-new <新全名> \
    --nick <旧昵称>:<新昵称> --cp <旧CP>:<新CP> --keep <旧姓>教官 <旧姓>队

# .epub：自动抽取后改名（一步到位）
python3 scripts/rename_novel.py --doc ./book.epub --out ./work/renamed.txt --auto \
    --gong-old <旧全名> --gong-new <新全名> \
    --shou-old <旧全名> --shou-new <新全名>
```

其余（发现名字、完全控制 mapping.json、校验）与「手动」一节完全一致——只是省掉了最前面的下载。

## 输入项说明

| 输入 | 含义 |
|---|---|
| `<book_id>` | 番茄小说链接末尾的数字 |
| `--doc <文件>` | 直接发来的小说文档（.txt / .md / .epub），跳过下载直接改名 |
| `<旧全名>` / `<新全名>` | 攻（gong）与受（shou）的全名，旧 → 新 |
| `--nick <旧>:<新>` | 给定名的昵称（例如角色的绰号） |
| `--cp <旧>:<新>` | CP / 情侣名 |
| `--keep <旧姓>…` | 需要保留的同姓 token（无关的 NPC） |

## 文件结构

| 路径 | 作用 |
|---|---|
| `SKILL.md` | 技能入口（触发规则 + 精简流程） |
| `scripts/download_book.sh` | 单次命令下载 EPUB（Web API 自动化） |
| `scripts/extract_epub.py` | 解包 + 按 OPF spine 抽取正文（含标题） |
| `scripts/discover_names.py` | 扫描并分类每个「旧姓+后缀」token |
| `scripts/rename_novel.py` | 参数化改名引擎（`--auto` / `--config` / `--doc`） |
| `references/api_reference.md` | 详细的 Web API + 二进制获取 + 排错 |
| `references/rename_guide.md` | mapping.json 字段、内建词表、边缘写法、模板 |

## 注意事项

- 下载脚本在首次运行时会自动获取 `TomatoNovelDownloader` 二进制（macOS / Linux /
  Windows，arm64 + amd64）。离线环境请设置
  `TND_BINARY=/path/to/TomatoNovelDownloader`。
- Web 服务必须在「单条命令内」启动并停止——长时间后台进程会在回合之间被回收，
  不要把下载拆到多条命令里。
- 亲属/头衔 vs NPC 的词表内置于脚本中；遇到生僻称呼时在脚本里扩展即可。

## 致谢 / Acknowledgements

本技能依赖 [zhongbai2333/Tomato-Novel-Downloader](https://github.com/zhongbai2333/Tomato-Novel-Downloader)
（MIT License, Copyright (c) 2025 zhongbai2333）提供的下载能力。脚本在**运行时**
从其 GitHub Releases 拉取对应的 `TomatoNovelDownloader` 二进制，本仓库**不包含**
该二进制或其源代码。

请遵守上游项目的使用约定：下载的小说仅供个人学习/阅读，不要转载小说文件，也不要外传其
API。

## 许可证

本仓库（skill 本身）采用 MIT —— 见 `LICENSE`。上游二进制遵循其各自的 MIT 许可。
