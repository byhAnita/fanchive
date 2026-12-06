[English](README.md) | **简体中文**

# Fanchive

在手机上“考古”：检索偶像早年的公开内容，内容来自多个来源。平台自带的搜索很难找到早年的内容。

> **状态：早期开发（pre-alpha）。** 目前只有设计文档，还没有代码。第 0 阶段（环境搭建与数据源探查）于 2026 年 12 月开始。详见[路线图](docs/ROADMAP.md)。

## 计划功能

- 从少量指定的公开来源收集文字内容，每位偶像一个 YAML **数据源包**（source pack）。
- 关键词检索（与 / 或 / 非）和正则检索；可按年份、来源、发布者筛选：偶像本人、官方账号、官方后援会、媒体、粉丝。
- 繁体与简体互相匹配；自动扩展别名（本名、昵称、英文名）。
- 中英双语网页应用（PWA），手机可用。
- 后续：语义检索，以及一个只依据存档作答、引用经过校验的事实核查智能体，使用你自己的大模型 API key。

## 首个演示

厉娜（2006 超级女声）。约 320 条内容，全部来自她本人的账号：

- 她的微博，经百度主页镜像（约 273 条）；
- 她的新浪博客（约 51 篇）。

数量来自 2026-12-06 的一次探查（[SOURCES.md](docs/SOURCES.md)）。

## 工作方式

在本地机器上抓取，保存每一份原始响应，解析并规范化后写入 Postgres，再把快照复制到一台小服务器，由它为 PWA 提供只读检索。数据流图：[DATAFLOW.md](docs/DATAFLOW.md)。

其他偶像的粉丝可以编写自己的数据源包，在本地运行爬虫，部署自己的实例。

计划技术栈：Python 3.12、FastAPI、Postgres、React + Vite + TypeScript、Docker Compose、GitHub Actions。

## 文档

文档目前只有英文版。

| 文档 | 内容 |
|---|---|
| [DESIGN.md](docs/DESIGN.md) | 架构、数据模型、检索、智能体 |
| [DATAFLOW.md](docs/DATAFLOW.md) | 数据如何流动、信任边界 |
| [ROADMAP.md](docs/ROADMAP.md) | 阶段与里程碑 |
| [SOURCES.md](docs/SOURCES.md) | 各数据源说明与探查结果 |
| [ETHICS.md](docs/ETHICS.md) | 抓取与发布规则 |
| [TECH_NOTES.md](docs/TECH_NOTES.md) | 每种技术为什么胜过简单做法 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 分支、提交、检查 |

## 伦理

Fanchive 只抓取指定的公开账号，速度很慢，不绕过登录或验证码。图片和视频只存链接，不存文件。本仓库只包含代码和配置，从不包含抓取到的内容。上线后，应用的“关于”页面会提供下架联系方式。详见 [ETHICS.md](docs/ETHICS.md)。

Fanchive 是粉丝项目，与厉娜本人、其经纪方、微博、百度、新浪均无关联。

## 许可证

代码采用 [MIT](LICENSE) 许可。抓取的内容不属于本仓库，版权归原作者所有。
