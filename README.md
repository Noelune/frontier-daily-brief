# 每日前沿摘要（frontier-daily-brief）

通过 GitHub Pages 发布的每日前沿简报静态页面：<https://noelune.github.io/frontier-daily-brief/>

## 内容

- 板块一：科技前沿事件
- 板块二：环境科学考研学术助力（重点、学习路径与今日观察）

## 文件

| 路径 | 说明 |
| --- | --- |
| `index.html` | 站点首页入口，自动探测并打开最新可用正文 |
| `latest.html` | 最新一期兼容入口，自动探测并打开最新可用正文 |
| `latest.js` | 在静态托管环境中读取归档索引并打开最新可用日期 |
| `archive.html` | 已发布日报的日期归档与无脚本回退页 |
| `2026-04-20.html` 至 `2026-04-24.html` | 按日期归档的五期日报正文 |
| `404.html` | 找不到页面时显示的错误页，链接回首页和五期归档 |
| `favicon.svg` | 站点 SVG favicon |
| `fonts/` | 三个 Noto 中文字体 `.woff2` 文件；仅 04-20 至 04-22 引用，04-23 与 04-24 使用系统字体栈 |
| `tools/check_site.py` | 零依赖静态检查器，检查重复 ID、站内链接、归档、残留、元数据、字体、重定向桩和 404 页 |
| `.github/workflows/check-site.yml` | 在 `push` 和 `pull_request` 时运行站点检查 |

## 本地预览

在仓库根目录启动静态服务器：

```sh
python3 -m http.server 8000
```

然后在另一个终端访问 `http://127.0.0.1:8000/`，或检查所有页面是否返回成功：

```sh
for page in index.html latest.html archive.html 404.html 2026-04-20.html 2026-04-21.html 2026-04-22.html 2026-04-23.html 2026-04-24.html; do
  curl -fsS -o /dev/null "http://127.0.0.1:8000/$page"
done
```

## 检查

本地运行与 GitHub Actions 相同的零依赖检查：

```sh
python3 tools/check_site.py
```

检查器当前覆盖 8 项：重复 ID、站内链接与锚点、五期归档、Markdown/占位残留、归档页 description、字体引用文件、首页/最新页动态入口契约，以及 404 页的首页和五期归档链接。

## 重定向

这是静态 GitHub Pages 站点，当前没有服务端 301/308 配置。因此 `index.html` 和 `latest.html` 由 `latest.js` 读取 `archive.html` 的日期索引并打开最新正文；JavaScript 不可用或未找到归档时，入口回退到 `archive.html`，不再把某个旧日期硬编码为“最新”。
