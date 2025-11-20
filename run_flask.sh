#!/bin/bash
# Flask Web应用启动脚本

cd "$(dirname "$0")"
cd src

# 检查Flask是否安装
if ! python3 -c "import flask" 2>/dev/null; then
    echo "Flask未安装，正在安装..."
    pip3 install flask>=2.3.0
fi

# 启动Flask应用
echo "启动Flask Web应用..."
echo "访问地址: http://localhost:7860"
python3 app.py

