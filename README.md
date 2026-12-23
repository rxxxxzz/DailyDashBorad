# AI 项目星图（GitHub 热点 AI 项目看板）

每天自动发现 GitHub 上最火热的 AI 项目，并以**星图**的形式展示：
圆点越大、颜色越红，代表项目热度越高；鼠标悬浮即可查看项目详情和中文简介。

## 项目特点

- **零后端架构**：数据采集脚本直接生成静态 JSON，前端纯静态部署，无需服务器和数据库
- **每日自动更新**：GitHub Actions 每天定时采集数据、构建前端并发布到 `gh-pages` 分支
- **热点 AI 项目发现**：覆盖 18 个核心 AI 主题 + 24 个 AI 产品 / 框架 / 配套 / 新兴方向主题 + 16 个关键词搜索，
  同时兼顾近 60 天新晋热门项目和高星标明星项目
- **热度模型与黑马保护**：综合今日新增、近 7 日日均增长、总 Stars、Forks、日均增速、相对增速、项目新鲜度和活跃度计算热度和黑马得分；
  榜单为黑马项目预留 30 个名额，避免有闪光点的高速增长项目被高星老项目隐藏
- **项目分类**：自动归类为 AI 框架、AI 产品、AI 配套、基础设施、模型与研究、多模态，可在页面按方向筛选
- **趋势与术语雷达**：统计热门 Topics 和术语（Harness、Memory、Context Engineering、MCP、Agent Skills 等）的数量与变化，
  日报中会指出当前 GitHub AI 社区的发力方向和正在升温的术语
- **AI 日报**：每日自动生成中文简报，点名热度最高项目和 Star 增长最快的 2-3 个项目；
  配置 `DEEPSEEK_API_KEY` 后由 DeepSeek 生成，未配置或调用失败时使用中文模板兜底
- **中文简介**：有中文描述的项目直接使用；英文项目通过 DeepSeek 批量生成中文简介
  （未配置 Key 时自动使用中文模板兜底，保证每个项目都有中文简介）
- **广泛发现**：覆盖 18 个 AI 主题标签 + 8 个关键词搜索，兼顾新晋项目与高星标的明星项目
- **可视化交互**：深空星图布局、搜索、按语言筛选、悬浮详情、点击直达 GitHub

## 项目结构

```
.
├── .github/workflows/update-data.yml   # 每日采集、构建并发布到 gh-pages
├── scripts/update_data.py              # GitHub 热点 AI 项目采集脚本（仅使用标准库）
├── frontend/                           # Vite + React 前端
│   ├── src/App.jsx                     # 星图布局与悬浮详情
│   ├── src/App.css
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
└── README.md
```

## 数据字段

`data/repos.json` 由采集脚本生成，主要字段：

| 字段 | 说明 |
| --- | --- |
| `full_name` | 仓库全名（owner/repo） |
| `description` / `description_zh` | 原始简介 / 中文简介 |
| `stars` / `forks` | 总 Stars / Forks |
| `daily_stars` | 相对上一次更新的新增 Stars |
| `weekly_avg_stars` | 近 7 日日均新增 Stars |
| `heat` | 综合热度得分 |
| `breakout_score` / `is_breakout` | 黑马得分 / 是否黑马项目 |
| `stars_per_day` | 项目生命周期内日均 Stars |
| `categories` | 项目方向分类列表 |
| `language` / `topics` | 编程语言 / 主题标签 |
| `created_at` / `pushed_at` | 创建时间 / 最近活跃时间 |

`data/history.json` 保存最近 45 天的 Stars 快照，用于计算增长趋势；
`data/trend_history.json` 保存每天的热门 Topics 与术语计数，用于计算术语升温。

## 本地验证环境

如果本机没有安装 Node.js / npm，可以使用项目内置的便携版 Node 验证环境（全部安装在 `.tools/` 目录，
不会修改系统全局环境）：

```bash
# 一次性安装便携版 Node.js 并安装前端依赖
bash scripts/setup-env.sh

# 在当前 shell 启用本地 Node/npm（支持 bash / zsh）
source scripts/env.sh
```

### 本地开发

采集数据到前端静态目录（需要网络；建议设置 `GITHUB_TOKEN` 避免触发速率限制）：

```bash
GITHUB_TOKEN=your_token python3 scripts/update_data.py --data-dir frontend/public/data
```

启动前端开发服务器：

```bash
source scripts/env.sh
cd frontend
npm run dev
```

构建生产静态文件：

```bash
source scripts/env.sh
cd frontend
npm run build
```

## 自动发布说明

- 定时任务：每天 UTC 00:00（北京时间 08:00）运行，也支持在 Actions 页面手动触发
- Workflow 会检出 `gh-pages` 分支（保留历史数据），运行采集脚本写入 `data/`，
  构建前端并将静态站点发布到 `gh-pages` 分支根目录
- 在 GitHub 仓库 **Settings → Secrets and variables → Actions** 配置：
  - Secret `DEEPSEEK_API_KEY`（必需，用于 AI 日报总结和中文简介生成）
  - Variable `DEEPSEEK_MODEL`（可选，默认 `deepseek-chat`）
  - Variable `DEEPSEEK_BASE_URL`（可选，默认 `https://api.deepseek.com`）
- API Key 只通过 GitHub Actions Secret 注入，不写入代码仓库；未配置时页面自动回退到中文模板日报
