# XChips (`https://xchips.org/`) — 可复用 SEO 与全渠道增长 SOP（实证版）

> 本文档沉淀自 2026-12-19 全流程真实上线与实测验证，覆盖**搜索引擎接入、高星开源 PR、高 DR 开发者社区分发、单主号信誉沉淀、门禁回访机制与实证验收**。所有命令均在仓库根目录 `/Users/copizzah/Desktop/work/hardware-arena` 验证通过。

---

## 0. 核心铁律（红线与反脆弱原则）

1. **单主号自然信誉，严禁多号 / 养马甲 / 买号**
   - 每个平台只维护 **1 个真实主号**（如 `ego-browser` `Profile 3` 绑定的 `hsy863551305@gmail.com`、GitHub `Shiyao-Huang`、Reddit `Zealousideal-Alarm11`、X `@shiyao178626`）。
   - 严禁批量注册小号或跨号互推同一域名：Reddit / HN / GitHub 的同域名关联风控一旦触发，会导致 `xchips.org` 整站域名被 shadowban。
   - **把「养号」换成「养仓库 Star 与内容资产」**：实测 15 个被拦目标中，只有 1 个（HN `fnop=toonew`）是账号账龄门禁，其余高权重门禁（`OpenAlternative`、`awesome-selfhosted-ai` ≥100★、`awesome-opensource-ai` ≥25★/30天）全部核验 GitHub 仓库 Star 数与库龄。
2. **零绕过、零付费目录、零明文密钥**
   - 遇到 Cloudflare Turnstile / CAPTCHA / 登录墙 / 付费墙（如 \$99–\$125 目录站），**绝不绕过、绝不付钱**，直接通过 `growth/ledger.py mark-probe` 记入 `referrer_probes` 防重复触碰。
   - 严禁将任何账号密码、Cookie、Token 写入 Git 仓库、SQLite 数据库或日志输出。
3. **浏览器空间严格隔离（并行会话零冲突）**
   - 使用 `ego-browser` 时，必须先查 `await listTaskSpaces()`，确认不触碰其他会话正在使用的空间（如隔壁 `rush-omni-growth`），用 `createTaskSpace("xchips-<purpose>", { profileId: "Profile 3" })` 创建独立空间，结束后必须显式调用 `await task.finish({ keep: [] })` 关闭。
4. **实证验收（`real` 反偷换概念）**
   - 只有公开 URL 实测返回 `HTTP 200` 且页面正文/API 字段（如 `status == "published"`、`listed_status == "listed"`）匹配预期，才可标记为 **LIVE / listed**；草稿、403、待审核 PR 必须诚实记为 `draft` 或 `pending_review`。

---

## 1. 阶段一：上线前站点与开源仓库底座验收

每次对外分发前，必须先通过以下 5 项硬检查（全部 exit 0 才允许对外投放）：

```bash
# 1. 单元测试（23/23 PASS）
python3 -m unittest discover -s tests -q

# 2. 物理 Roofline 校准误差（必须 MAPE = 2.00%）
python3 sim.py --calibrate

# 3. 静态页与主应用零差异校验（必须 PARITY: OK）
diff -q web/arena.html docs/index.html && echo "PARITY: OK"

# 4. 关键 SEO 端点公网 HTTP 200 抽检
for u in \
  "https://xchips.org/" \
  "https://xchips.org/zh/" \
  "https://xchips.org/ja/" \
  "https://xchips.org/ko/" \
  "https://xchips.org/sitemap.xml" \
  "https://xchips.org/llms.txt" \
  "https://xchips.org/zh/llms.txt" \
  "https://xchips.org/og-card.png"; do
  printf "%s -> HTTP %s\n" "$u" "$(curl -s -o /dev/null -w '%{http_code}' "$u")"
done

# 5. GitHub 仓库元数据与 Release 可信度（MIT LICENSE + 视觉 README + Homepage + Topics + v2.0.0）
gh repo view Shiyao-Huang/hardware-arena \
  --json homepageUrl,repositoryTopics,licenseInfo,latestRelease \
  --jq '{homepageUrl, license:.licenseInfo.spdxId, release:.latestRelease.tagName, topics:[.repositoryTopics[].name]}'
```

**仓库 SEO 元数据一次性/更新命令：**

```bash
gh repo edit Shiyao-Huang/hardware-arena \
  --homepage "https://xchips.org/" \
  --add-topic edge-ai --add-topic llm-benchmark --add-topic npu \
  --add-topic rk3588 --add-topic qwen3 --add-topic gemma4 \
  --add-topic roofline --add-topic llama-cpp --add-topic apple-silicon --add-topic jetson
```

---

## 2. 阶段二：三大搜索引擎秒级接入 SOP（Google + Bing + IndexNow）

### 2.1 Google Search Console（HTML 文件验证，无需碰 DNS）
1. 在 `ego-browser`（`Profile 3`）打开 `https://search.google.com/search-console/welcome` → 点击 **添加网站** → 选择 **网址前缀** → 填入 `https://xchips.org/`。
2. 下载推荐的 HTML 验证文件（本仓已固化 `docs/google1817947540c215d8.html`，**切勿删除**），提交并推送至 `origin/main`：
   ```bash
   git add docs/google*.html && git commit -m "Add GSC HTML verification file" && git push origin main
   ```
3. 轮询确认 `https://xchips.org/google1817947540c215d8.html` 返回 `HTTP 200` 后，在 GSC 点击 **验证**。
4. 进入 `站点地图`（`/search-console/sitemaps?resource_id=https%3A%2F%2Fxchips.org%2F`），提交 `sitemap.xml`，核验状态为 **`成功`** 且发现页数等于 `docs/sitemap.xml` 总数（当前 `470`）。
5. 使用顶部 `网址检查` 对核心入口页（`/`、`/zh/`、`/ja/`、`/ko/`、`/models/qwen35_2b/`）逐一核验收录或点击 **请求编入索引**。

### 2.2 Bing Webmaster Tools（覆盖 Bing / Copilot / ChatGPT Search / DuckDuckGo）
1. 在 `ego-browser` 打开 `https://www.bing.com/webmasters/about` → 使用同一 Google 账号登录。
2. 点击左侧网站选择器 → **Add a site** → **Import from Google Search Console** → **仅勾选 `https://xchips.org/`**（严禁顺带勾选无关域名）→ 点击 **Import**。
3. 进入 `Sitemaps` 提交 `https://xchips.org/sitemap.xml`，确认 `Known sitemaps: 1`、`Sitemaps with errors: 0`。

### 2.3 IndexNow 即时推送（每次大规模新增/更新页面后执行）
- 密钥文件已部署在 `docs/9f4c2a8e7b1d6034c8a5e2f17b90d34a.txt`（公网 `HTTP 200`）。
- 首次推送若遇 `403 SiteVerificationNotCompleted`，等待 2 分钟后重试即可返回 `HTTP 200`：
  ```bash
  python3 growth/ledger.py indexnow
  ```

---

## 3. 阶段三：高星 GitHub Awesome PR 与 `llms.txt` 索引 SOP

### 3.1 提交前强制审计（杜绝被拒 / 封号）
1. 检查目标仓库最近 6 个月是否有合并记录（`gh pr list -R <owner/repo> --state merged --limit 5`）。
2. 读取 `CONTRIBUTING.md` 和 `.github/workflows/`，核对所有硬门槛：
   - **Star / 库龄 / 协作者门槛**不满足时，**直接跳过**并调用 `ledger.py mark-probe --mode star_or_age_gate`。
   - **双语 / Changelog 要求**（如 `ikaijua/Awesome-AITools` 要求同步改 `README.md` + `README-CN.md` + `CHANGELOG.md`，并在 PR 正文透明披露作者身份与差异化）。
   - **自动门禁标题规范**（如 `thedaviddias/llms-txt-hub` 要求 PR 标题以 `feat(community):` 开头且只新增 `packages/content/data/websites/<slug>-llms-txt.mdx`，绝不手改 `data/websites.json`）。
3. 所有临时 Fork 克隆统一在 `/tmp/xchips-prs-*` 中执行，设置干净的 commit 作者，完成后立即删除临时目录：
   ```bash
   git config user.name "Shiyao-Huang"
   git config user.email "102647710+Shiyao-Huang@users.noreply.github.com"
   ```
4. **Day-0 节奏硬限制**：第 1 周控制在 ~10 个精选 PR；每提交一个立即 `ledger.py mark-success --method github_pr --listed-status pending_review`；每周运行 `python3 growth/ledger.py check-prs` 自动核对 `merged / open / closed` 状态与 CI 检查。

---

## 4. 阶段四：高 DR 开发者社区分发与防风控节奏

### 4.1 优先级分层与差异化切角（避免重复内容降权）
| 梯队 | 渠道 | 特点与防风控要点 | 内容切角（各站差异化） |
| :--- | :--- | :--- | :--- |
| **T1 · 不卡新号高 DR 技术站** | **Dev.to** (`DR 85`)、**Hashnode** (`DR 89`, `xchips.hashnode.dev`)、**Zenn** (`DR 83`, 日本)、**Qiita** (`DR 87`, 日本) | 1-click Google OAuth 即可发；不触发新号限流；可上传 `docs/og-card.png` 封面图 | Dev.to 讲「TOPS 陷阱 + 82 芯实测表」；Hashnode 讲「2.00% MAPE Roofline 抓出 10× 厂商误报」；Zenn 讲「Hailo-10H vs RK3588 / Pi 5 日语实测对比」 |
| **T2 · 精准垂直社区** | **Reddit** (`DR 97`：`r/MiniPCs`、`r/LocalLLaMA`、`r/JetsonNano`、`r/homelab`)、**X** (`DR 94`, `@shiyao178626`) | Reddit 严守 **9:1 原则**，同一账号**不同子版至少间隔 ≥4–6 小时**（最好隔天），禁止在相邻窗口内连发多项目自荐；X 首发 2 条线程（主推带 `https://xchips.org/` 自动展图，续推补 Qwen3.5 数据与 MIT 仓库） | 按子版定制实测片段（`r/MiniPCs` 侧重 M4–M6 / Ryzen AI Max / DGX Spark；`r/JetsonNano` 侧重 Orin Nano / AGX Thor） |
| **T3 · 需人工点击/账龄成熟后解锁** | **Hacker News** (`DR 91`)、**V2EX** (`DR 82`)、**FutureTools** (`DR 73`)、**Product Hunt** (`DR 91`) | HN 需主号自然攒 20–50 Karma + 1–2 周账龄后解锁新域名提交；V2EX / FutureTools / PH 有 Cloudflare Turnstile，由人工点选验证后提交 | 首发即附「作者第一条技术回复」，只讲真实工程细节与实测数字 |

### 4.2 发布后硬核验（防“假发布”陷阱）
- 任何平台点击 Publish 后，必须做 **公网独立验证**（`curl -sI` 返回 `HTTP 200` 或访客态 API 核对 `status == "published"` / 实际 URL 含正文关键词）：
  - **X 避坑**：抓主页最新推文链接时必须过滤掉 `Pinned` 置顶推文，按正文包含 `XChips` 匹配真实 `status/<id>`。
  - **Zenn 避坑**：必须通过 `/api/articles/<slug>` 核对 `status == "published"` 与 `published_at != null`，否则草稿不可计入 `listed`。

---

## 5. 阶段五：门禁回访触发器（养仓升级表）

定期检查 `gh repo view Shiyao-Huang/hardware-arena --json stargazerCount,createdAt`，达到阈值后按表回访 `referrer_probes` 中暂缓的高权重目标：

| 仓库里程碑 | 立即解锁并回访的目标 | 操作方式 |
| :--- | :--- | :--- |
| **自然运行 ≥14 天 + HN 20–50 Karma** | Hacker News (`news.ycombinator.com/submit`) | 单主号提交 `https://xchips.org/` + 首条技术评论 |
| **GitHub ≥25★ 且库龄 ≥30 天** | `tonyzedginidze/awesome-opensource-ai`、`OpenAlternative` | 提合规 PR / 用已绑 Google 账号提交免费收录 |
| **GitHub ≥100★** | `glincker/awesome-selfhosted-ai`、新一轮 `awesome-*` 精选仓 | 提合规 PR（每批 ≤5 个） |
| **GitHub ≥500★** | `EthicalML/awesome-production-machine-learning` | 提合规 PR |

---

## 6. 阶段六：6 表 SQLite 台账维护与日常巡检命令

所有操作必须落库到 `growth/xchips_growth.db`（已 gitignore，仅本地持久化），并通过 [ledger.py](ledger.py) 统一读写：

```bash
# 每日种子抓取（已配置定时任务 XChips Daily Backlink & Seed Harvest，09:00 CST）
python3 growth/ledger.py harvest-devto --tags edgeai,localllm,ollama,raspberrypi,hardware,quantization --per-tag 15 --max-articles 40

# 每周 PR 与收录状态对账（已配置定时任务 XChips Weekly PR & Listing Audit，周日 10:00 CST）
python3 growth/ledger.py check-prs
python3 growth/ledger.py status

# 记录成功提交 / 正式上线
python3 growth/ledger.py mark-success \
  --target-id <ID> --worker outreach-specialist \
  --entry-url "<PUBLIC_URL>" --listed-url "<PUBLIC_URL>" \
  --method ego_browser --listed-status listed --notes "<SUMMARY>"

# 记录被门禁 / CAPTCHA 拦截（禁止绕过，防止重复触碰）
python3 growth/ledger.py mark-probe \
  --target-id <ID> --mode <captcha|account_age_gate|star_or_age_gate|paid_only> \
  --reason "<EXACT_REASON>"
```

---

## 7. 每次增长冲刺的四列表验收模板

每轮冲刺结束，必须基于真实命令与公网响应输出四列表，禁止引用旧结果：

| 检查项 | 验收标准 | 实测值 | 弱点 / 后续动作 |
| :--- | :--- | :--- | :--- |
| 站点与工程回归 | 单测 23/23 PASS、MAPE 2.00%、静动态 0 diff | 填写实跑命令输出 | 若失败立即阻断投放 |
| 搜索引擎收录 | GSC + Bing WMT + IndexNow 均成功无错 | 填写实际发现页数与 HTTP 状态 | 定期查 GSC 覆盖率错误 |
| 公网外链与 PR | `curl HTTP 200` + `check-prs` `errors: []` | 逐条列出实测链接与状态 | 跟踪 `pending_review -> listed` |
| 台账与仓库卫生 | `ledger.py status` 对账一致、`git status` 干净、无明文密钥 | 填写 6 表精确行数与 `HEAD` SHA | 确认 `ego-browser` 空间已关闭 |
