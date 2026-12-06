# Fanchive

**[中文](#中文) | [English](#english)**

---

## English

**Fanchive** is an open-source archive and search tool for fans who dig up an idol's or actor's early public content (fans call this *考古*, "archaeology").

Platform search on Weibo, Tieba and media sites is weak for old content. Fanchive crawls a small, curated set of sources into a local database, then lets anyone search it from a phone:

- **Keyword search** with AND / OR, e.g. reports mentioning idol A *and* idol B
- **Regular-expression search**
- **Filter by year range** (e.g. 2006–2010)
- **Filter by platform and source** (specific Weibo accounts, Tieba bars, media sites)
- **Filter by source credibility**: the idol herself, official (studio, company), fan club, media, fan; featured (精华) posts only
- **Alias expansion**: one search covers an idol's real name, nicknames and English name
- **zh / en interface**, installable as a PWA

Planned: semantic (hybrid) search and a **bring-your-own-key fact-check agent** that checks a statement against the archive and answers with verified citations.

### How it works

```
packs/<idol>.yaml        which accounts, bars, sites, aliases, years
   ↓
crawler adapters         weibo · tieba · sina_blog · news · wayback · (reddit…)
   ↓
data/raw/                original JSON/HTML, kept for re-parsing
   ↓
normalize → Postgres     one documents table, credibility tiers
   ↓  snapshot
FastAPI search API       public, read-only, rate-limited
   ↓
PWA (zh/en)              + BYOK fact-check agent (later)
```

Two kinds of users:

1. **Fans of an idol that already has a deployed archive**: just open the PWA and search.
2. **Fans of another idol**: clone the repo, write a source pack (YAML), run the crawler locally, and deploy your own instance.

### Status

Early development. First demo: 厉娜 (2006 Super Girl), years 2005–2015.
See [docs/ROADMAP.md](docs/ROADMAP.md).

### Docs

- [docs/DESIGN.md](docs/DESIGN.md): architecture, data model, sources, search, agent
- [docs/ROADMAP.md](docs/ROADMAP.md): phases and milestones
- [docs/ETHICS.md](docs/ETHICS.md): crawling and publishing rules
- [CONTRIBUTING.md](CONTRIBUTING.md): git branches, commits, pull requests

### License

Code: MIT. Crawled content is **not** part of this repository and belongs to its original authors. See [docs/ETHICS.md](docs/ETHICS.md).

---

## 中文

**Fanchive** 是一个开源的偶像/演员早期公开内容“考古”检索工具。

微博、贴吧和媒体网站自带的搜索很难找到早年的内容。Fanchive 先把一小批精选来源抓取到本地数据库，然后任何人都可以用手机搜索：

- **多关键词搜索**（AND / OR），例如同时提到 A 和 B 的报道
- **正则表达式搜索**
- **按年份范围筛选**（如 2006–2010）
- **按平台和来源筛选**（指定微博账号、贴吧、媒体网站）
- **按来源可信度筛选**：本人、官方（工作室、公司）、官方粉丝团、媒体、粉丝；只看精华帖
- **别名扩展**：一次搜索覆盖本名、昵称、英文名
- **中英文界面**，可作为 PWA 安装到手机

计划中：语义（混合）搜索，以及**自带 API Key 的事实核查智能体**：输入一句说法，对照档案给出带有已验证引用的结论。

### 使用方式

1. **已有档案的偶像的粉丝**：直接打开 PWA 搜索。
2. **其他偶像的粉丝**：克隆仓库，编写来源配置（YAML），本地运行爬虫，部署自己的实例。

### 状态

早期开发中。首个演示：厉娜（2006 超级女声），年份范围 2005–2015。

### 许可

代码采用 MIT 许可。抓取的内容**不**属于本仓库，版权归原作者所有。详见 [docs/ETHICS.md](docs/ETHICS.md)。
