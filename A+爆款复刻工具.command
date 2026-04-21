#!/bin/bash
# A+ 爆款复刻工具 v2 - 双击启动
# 启动 Flask 后端并自动打开浏览器

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
WEBAPP_DIR="$SCRIPT_DIR/webapp"
PORT=5001
URL="http://localhost:$PORT"

echo "================================================"
echo "  A+ 爆款复刻工具 v2 启动中..."
echo "  访问地址: $URL"
echo "  关闭此窗口即可停止服务"
echo "================================================"

# 检测 Python
if command -v /opt/homebrew/bin/python3.14 &>/dev/null; then
  PYTHON="/opt/homebrew/bin/python3.14"
elif command -v python3 &>/dev/null; then
  PYTHON="python3"
else
  echo "错误：未找到 Python3，请先安装 Python"
  read -p "按回车键退出..."
  exit 1
fi

echo "Python: $PYTHON"

# 清理旧进程（v1 用 8765，v2 用 5001）
for P in 8765 $PORT; do
  OLD_PID=$(lsof -ti :$P 2>/dev/null)
  if [ -n "$OLD_PID" ]; then
    echo "发现端口 $P 被占用 (PID: $OLD_PID)，正在关闭旧进程..."
    kill $OLD_PID 2>/dev/null
    sleep 1
  fi
done

# 检查依赖
echo "检查依赖..."
$PYTHON -c "import flask, requests, PIL" 2>/dev/null
if [ $? -ne 0 ]; then
  echo "正在安装依赖 (flask, requests, Pillow)..."
  $PYTHON -m pip install flask requests Pillow --quiet
fi

# 同步生成独立 HTML 文件
SCRIPTS_DIR="$SCRIPT_DIR/scripts"
if [ -f "$SCRIPTS_DIR/build_single_html.py" ]; then
  echo "同步生成 aplus_tool.html..."
  $PYTHON "$SCRIPTS_DIR/build_single_html.py"
fi

# 延迟打开浏览器
(sleep 2 && open "$URL") &

# 启动 Flask 应用
cd "$WEBAPP_DIR"
$PYTHON app.py
