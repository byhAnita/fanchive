[English](README.md) | **简体中文**

# Fanchive

在手机上按时间顺序读偶像的公开内容，也能搜索。粉丝管翻找早年内容叫“考古”，而平台自带的搜索很难找到早年的内容。Fanchive 把多个来源的内容收进同一个存档。

> **状态：v0.6.1。** 应用已上线，可以搜索：全部内容可按年份、按时间顺序阅读，按意思搜索、关键词和正则搜索由一台小服务器回答；还可以用你自己的 DeepSeek 密钥，拿帖子核实一句话。详见[路线图](docs/ROADMAP.md)。

## 打开应用

**https://byhanita.github.io/fanchive/**：2026-12-10 起上线，2026-12-11 起可以搜索（v0.3.0），2026-12-12 起可以按意思搜索（v0.4.0），2026-12-13 起可以核实一句话（v0.5.0；v0.6.0 起读全部帖子）。每位访客可以连续搜索 30 次，之后每分钟 30 次。

快速指南：

- **按时间读**：点一个年份，或点 **从头读起**；每条内容都有 **更早** / **更晚**。
- **搜索**（本地运行，或 v0.3.0 起）：在搜索框里输入；**筛选** 里有更多选项。
- **核实一句话**（v0.5.0 起）：首页的卡片；需要你自己的 DeepSeek API 密钥。
- **安装**：Safari →“分享”→“添加到主屏幕”。

完整步骤见[使用方法](#使用方法)。

## 第一个存档：厉娜

厉娜（2006 超级女声）：325 条内容，全部来自她本人的账号。

- 她的新浪博客：51 篇，2007 至 2010 年。
- 她的微博，经百度主页镜像：274 条，2018 至 2026 年。镜像里没有更早的内容，所以 2010 至 2018 年暂时是空白。

数量来自 2026-12-07 的抓取（[SOURCES.md](docs/SOURCES.md)）。

## 功能

- **按时间读。** 年份条显示每年有多少条内容。点一个年份，或者点 **从头读起**，从最早的一条开始。每条内容都有 **更早** / **更晚** 链接。
- **按意思搜索。** 搜索框按内容和输入的意思有多接近来排序，换一种说法或用英文也能找到没有相同字词的内容（最接近的 50 条；服务器上的一个小型多语言模型，再结合关键词匹配）。要精确匹配字词，改成 **最早在前** 或 **最新在前**。
- **搜索。** 在标题和正文里搜索文字。**筛选** 里还可以搜包含任一词、排除词、正则表达式，选年份范围和来源，选最早或最新在前。结果里会标出命中的文字。
- **核实一句话。** 输入一句关于她的话，由大模型读完全部帖子，判断帖子是支持、相反，还是找不到依据，并按日期引用帖子原文。引文在服务器上逐字核对。使用你自己的 DeepSeek API 密钥：每次核实时随请求发送，服务器不保存；应用只把它留在当前打开的页面里，除非你选择记住它。
- **繁体与简体互相匹配**，全角与半角、大小写也一样。
- **每条内容都链接到原文**，有存档副本时也链接过去。照片和视频留在原网站：应用显示有几张，并给出链接。
- **为手机设计。** 可以安装成应用（PWA），离线也能打开，但搜索需要联网。中文或英文界面，浅色或深色，标准或放大文字。
- **关于页。** 人物资料（每一项都注明出处）、各来源每年的内容数、隐私规则，以及如何申请删除某条内容。
- **每位偶像一个配置文件。** 偶像、她的来源、配色和资料都写在一个 YAML **数据源包**（source pack）里（[packs/lina.yaml](packs/lina.yaml)）。其他偶像的粉丝可以写自己的数据源包，运行自己的实例。

## 使用方法

1. 在首页点 **按年份浏览** 里的某一年，或者点 **从头读起**。
2. 也可以在搜索框里输入。**筛选** 打开高级搜索，点 **应用** 开始搜索。
3. 点一条结果阅读全文。**更早** 和 **更晚** 按时间前后翻；**看原文** 打开原网站。
4. 要核实一句话，点首页的 **核实一句话**。输入这句话，点 **核实**。还没有密钥时会打开 **模型与密钥** 面板，里面有获取 DeepSeek 密钥的简短指南。
5. 右上角的按钮切换浅色/深色、文字大小和语言，并打开 **关于**。
6. 安装到 iPhone：用 Safari 打开，点“分享”，再点“添加到主屏幕”。安装后的应用名叫 Fanchive。

搜索链接可以直接分享：关键词、筛选条件和页码都在网址里。

## 在本地运行

需要 Docker、[uv](https://docs.astral.sh/uv/) 和 Node 24。以下命令在 bash 里、从仓库根目录运行。

```bash
cp .env.example .env                  # 然后改 POSTGRES_PASSWORD（数据库地址会沿用它）
docker compose up -d --wait db        # Postgres 16，监听 127.0.0.1:5432
set -a && . ./.env && set +a          # 把配置读进 shell

cd backend && uv sync
uv run alembic upgrade head           # 建表
# 抓取会访问真实网站，速度很慢（每次请求间隔 3 秒）。请先读 docs/ETHICS.md。
uv run fanchive crawl --pack ../packs/lina.yaml --source lina_blog --data-dir ../data          # 约 3 分钟
uv run fanchive crawl --pack ../packs/lina.yaml --source lina_weibo_baidu --data-dir ../data   # 约 2 分钟
uv run fanchive load  --pack ../packs/lina.yaml --source lina_blog --data-dir ../data
uv run fanchive load  --pack ../packs/lina.yaml --source lina_weibo_baidu --data-dir ../data
uv run fanchive serve                 # API 在 http://127.0.0.1:8000，文档在 /api/docs
```

再开一个终端：

```bash
cd web && npm ci && npm run build && npm run preview   # 应用在 http://localhost:4173
```

也可以用 `npm run dev`，开发服务器在 5173 端口。两者都把 `/api` 转给 `fanchive serve`。测试和其他命令见 [CONTRIBUTING.md](CONTRIBUTING.md) 和 [CLAUDE.md](CLAUDE.md)。

## 工作方式

爬虫在本地机器上运行，保存每一份原始响应，再把内容解析、规范化后写入 Postgres。FastAPI 服务器负责搜索和阅读请求，React PWA 调用它。以后会把数据库快照复制到一台小服务器上，公开提供只读访问。数据流图：[DATAFLOW.md](docs/DATAFLOW.md)。

## 技术栈

| 部分 | 工具 |
|---|---|
| 爬虫与数据处理 | Python 3.12、httpx、Beautiful Soup + lxml、pydantic、OpenCC（繁转简） |
| 数据库 | PostgreSQL 16、SQLAlchemy 2、Alembic 迁移 |
| API | FastAPI、uvicorn；OpenAPI 描述，网页应用的类型由它生成 |
| 网页应用 | React 19、React Router、TypeScript、Vite、vite-plugin-pwa（Workbox）；CSS modules，不用 UI 框架 |
| 质量 | pytest + Hypothesis、ruff、mypy（strict）；vitest + Testing Library、ESLint；每个新测试都要在故意改坏的代码上确认会失败 |
| 基础设施 | Docker Compose、GitHub Actions（CI 用 Postgres 服务容器跑测试） |

每种技术为什么胜过简单做法：[TECH_NOTES.md](docs/TECH_NOTES.md)。

## 文档

文档目前只有英文版。

| 文档 | 内容 |
|---|---|
| [DESIGN.md](docs/DESIGN.md) | 架构、数据模型、检索、API、网页应用 |
| [DATAFLOW.md](docs/DATAFLOW.md) | 数据如何流动、信任边界 |
| [ROADMAP.md](docs/ROADMAP.md) | 阶段与里程碑 |
| [SOURCES.md](docs/SOURCES.md) | 各数据源说明与探查结果 |
| [ETHICS.md](docs/ETHICS.md) | 抓取与发布规则 |
| [TECH_NOTES.md](docs/TECH_NOTES.md) | 每种技术为什么胜过简单做法 |
| [EVAL.md](docs/EVAL.md) | 核实功能的评估：准确率、引用、成本、出错的句子（英文） |
| [CHANGELOG.md](CHANGELOG.md) | 每个版本包含什么 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 分支、提交、检查 |

## 接下来

- 第 2 阶段：公开部署（应用放在 GitHub Pages 上，API 放在一台小服务器上）。部署工作流和发布脚本已经就绪（[DESIGN §11](docs/DESIGN.md#11-deployment)）。
- 第 3 阶段：核实功能的评估见 [EVAL.md](docs/EVAL.md)（留出的句子：v0.6.0 起把整个档案交给模型，约 99% 正确；v0.5.0 只给最接近的 8 条帖子，约 83%）；以后支持更多大模型服务商。
- 第 4 阶段：更多来源，先直接抓取她的微博账号，补上 2010 至 2018 年的空白。

## 伦理

Fanchive 只抓取指定的公开账号，速度很慢，不绕过登录或验证码。图片和视频只存链接，不存文件。本仓库只包含代码和配置，从不包含抓取到的内容。应用的“关于”页写明了如何申请删除某条内容。详见 [ETHICS.md](docs/ETHICS.md)。

Fanchive 是粉丝项目，与厉娜本人、其经纪方、微博、百度、新浪均无关联。

## 许可证

代码采用 [MIT](LICENSE) 许可。抓取的内容不属于本仓库，版权归原作者所有。
