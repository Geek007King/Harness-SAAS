#!/usr/bin/env python3
"""将 webapp 的 index.html + style.css + app.js 合并为单文件 aplus_tool.html"""

import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEBAPP = os.path.join(BASE, "webapp")

# 读取源文件
with open(os.path.join(WEBAPP, "templates", "index.html"), encoding="utf-8") as f:
    html = f.read()
with open(os.path.join(WEBAPP, "static", "style.css"), encoding="utf-8") as f:
    css = f.read()
with open(os.path.join(WEBAPP, "static", "app.js"), encoding="utf-8") as f:
    js = f.read()

# 1. 将 <link> 替换为 <style> 内联
html = html.replace(
    '<link rel="stylesheet" href="/static/style.css">',
    f"<style>\n{css}\n  </style>",
)

# 2. 将 <script src> 替换为 <script> 内联
html = html.replace(
    '<script src="/static/app.js"></script>',
    f"<script>\n{js}\n  </script>",
)

# 写出
out_path = os.path.join(BASE, "aplus_tool.html")
with open(out_path, "w", encoding="utf-8") as f:
    f.write(html)

lines = html.count("\n") + 1
print(f"OK: {out_path}")
print(f"Lines: {lines}")
