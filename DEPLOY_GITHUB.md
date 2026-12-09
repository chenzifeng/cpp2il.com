# CPP2IL V5.4 — 上传 GitHub 即用版

## 1. 更新仓库

先备份原仓库，解压本 ZIP。将解压后的文件（包含 `.github`、`.gitignore`）放到现有仓库根目录，不要把 ZIP 文件本身上传，也不要额外套一层目录。建议用 GitHub Desktop 或 Git 提交整个更新；GitHub 网页一次最多上传100个文件。

旧版仓库中的废弃文件要实际删除，不能只覆盖：`.github/workflows/seo-news.yml`、`BOOTSTRAP_WINDOWS.cmd`、`RUN_KILO_WINDOWS.cmd`、`scripts/bootstrap.py`、`scripts/news_localize.py`、`scripts/news_summary.py`、`scripts/editorial_drafts.py`、`scripts/editorial_articles.py` 等旧 AI 翻译/生成脚本。请以本 ZIP 的目录为准替换项目源文件，保留 `.git` 和仓库设置，不要删除自己的其他文件。`dist/` 是可预览的构建结果，Git 会忽略它，部署工作流自动重建。

## 2. 推荐：已有 Cloudflare Pages Git 集成

只需保持 Pages 连接当前 GitHub 仓库，并在 Pages 的 Build configuration 一次性设置：

- Production branch: 当前正式分支（通常 main 或 master）
- Framework preset: None
- Root directory: 留空（仓库根）
- Build command: `python -m pip install -r requirements.txt && python scripts/site_build.py && python scripts/validate_site.py`
- Build output directory: `dist`

GitHub Variables 中 `ENABLE_PRODUCTION` 保持 false/未设置，`DEPLOY_TARGET` 不设置或设为 `cloudflare-git`，不要同时打开 Wrangler 发布。GitHub Actions 的 news 工作流使用 GITHUB_TOKEN 提交新闻后，第三方 Git 集成通常可感知提交；需要在 Cloudflare 部署记录中确认一次。如果没有触发，改用下面的 Wrangler 发布链路，而非依赖重复的 GitHub push 触发器。

## 3. 可选：GitHub Actions + Cloudflare Wrangler

只有选择此方式时，关闭 Cloudflare Git 自动生产部署。GitHub Settings → Secrets and variables → Actions 配置：

- Variables: `ENABLE_PRODUCTION=true`, `DEPLOY_TARGET=cloudflare`, `PAUSE_PRODUCTION=false`, `CLOUDFLARE_PAGES_PROJECT`（实际项目名）, `CLOUDFLARE_PRODUCTION_BRANCH`（实际分支）, `WRANGLER_VERSION`（经审查的精确版本，至少 4.59.1）
- Secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`

此时 news 工作流在有新公开内容时直接调用 publish 工作流，无需依赖 bot commit 再次触发 push 工作流。可选 `GSC_SERVICE_ACCOUNT_JSON` / `INDEXNOW_KEY` 需真实账号配置，未配置不会伪造统计。

## 4. 可选：真正由 GitHub Pages 托管

只在确实要从 Cloudflare Pages 迁移到 GitHub Pages 时使用（两者二选一）：Settings → Pages → Source → GitHub Actions；设置自定义域名 `cpp2il.com` 并完成 DNS/HTTPS；Actions Variables 设置 `DEPLOY_TARGET=github-pages`、`ENABLE_PRODUCTION=false`、`PAUSE_PRODUCTION=false`。运行 `Publish · GitHub Pages (optional)`。工作流按默认分支提交和每6小时构建部署，覆盖新闻 bot 提交无法触发 push workflow 的情况。不要把 `username.github.io/repo/` 子路径当作正式地址：本项目的绝对资源路径和 SEO canonical 面向 cpp2il.com。GitHub Pages 不执行 Cloudflare `_redirects` / `_headers`，迁移前应另行验证旧 URL 和安全响应头；优先推荐原有 Cloudflare Pages 托管。未在真实账号执行此可选工作流。

## 5. 自动运营

- 每6小时采集 RSS/Atom、GitHub 与 HN，384个配置渠道；新闻标题与原语言保留，不翻译或改写。
- AI 仅审核新候选新闻（包括 GitHub hot），审核失败/拒绝/不明确不放行未审核新闻。官网自有技术文章及配置中明确列出的7个 arXiv 研究论文来源不调用AI审核；论文仍经过本地相关性、来源、时效及去重筛选。默认免费服务路由，按授权与限流规则运行。`AI_PROVIDERS` 可选限制渠道；`KILO_API_KEY` 可选。LLM7/MLVoca 默认禁用。
- 官网固定内容离线构建，语言包使用可读英文键（特殊原文通过 source-en.json / source-zh-CN.json 映射）。30种配置语言均具备完整语言包：简体中文、英文为原文；繁体中文为简繁转换；其余27种为直接翻译。非法律页面可静态发布；所有翻译语言的法律译文待人工批准，正式链接回原文。
- 首页优先 `?lang=...`、手动选择记忆、浏览器首选语言、英文回退；明确语言 URL 不跳转。未生成的语言不进入选择器或 Sitemap。
- 原有备案号、12px 备案图标、视频与工作台演示保留。已有历史新闻保留；新新闻以原始标题、来源与链接呈现，不全文转载。
- GitHub Actions 的新闻任务需要允许写入仓库内容；若分支保护禁止 bot 推送，需按团队规则安排受控发布，不要禁用安全门禁。
- CI、本地语言清单、来源巡检与搜索报告不调用 AI。已移除所有自动翻译、AI 文章生成任务。

本地：`BUILD_WINDOWS.cmd`（无需 AI）；`NEWS_WINDOWS.cmd`（联网采集和 AI 审核）；`AI_ROUTER_WINDOWS.cmd`（可选测试审核接口）。

## 6. 验收边界

本地通过 Python 回归、30种语言包完整性/结构校验、语言识别测试、静态 SEO 检查、工作流 YAML 检查；API 实时审核、384个来源实时健康、生产发布、真实浏览器导航及法律译文人工批准仍需要验收。不能仅凭上传宣布全部上线成功。
