# qq-news-digest

免 Gmail、零 API Key 的 QQ 邮箱定时新闻推送（北京时间每日 07:00 / 12:00 / 22:00 自动发送，涵盖科技与 AI、国际与时事政治、娱乐与八卦，国外约 8 : 国内 2，近 7 天自动去重）。

## 3 步部署

1. **上传文件到你的 GitHub 私有仓库**
   新建私有仓库（如 `qq-news-digest`），将以下文件上传：
   - `digest.py`
   - `requirements.txt`
   - `sent_history.json`
   - `.github/workflows/news-digest.yml`（将下载的 `news-digest.yml` 放到 `.github/workflows/` 目录下）

2. **在 GitHub Secrets 填入邮箱凭据**
   打开仓库 **Settings → Secrets and variables → Actions → New repository secret**，添加：
   - `QQ_EMAIL`：你的 QQ 邮箱（`your-email@qq.com`）
   - `QQ_SMTP_CODE`：在 QQ 邮箱 **设置 → 账号与安全 → 安全设置** 中开启 POP3/IMAP/SMTP 服务后生成的 16 位授权码

   > 可选：日后若想自动将英文新闻翻译为中文并生成 1–2 句精炼摘要，再额外添加 `LLM_API_KEY`、`LLM_BASE_URL`（默认 `https://api.openai.com/v1`）、`LLM_MODEL`（默认 `gpt-4o-mini`）。

3. **手动运行测试**
   打开仓库 **Actions** 页面 → 选中 **QQ Mail News Digest** → 点击 **Run workflow**，几秒后去 QQ 邮箱查收测试邮件。后续每天将按北京时间 07:00 / 12:00 / 22:00 自动推送并回写 `sent_history.json`。
