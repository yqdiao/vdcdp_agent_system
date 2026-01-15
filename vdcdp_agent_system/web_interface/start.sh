#!/bin/bash
# Web可视化界面启动脚本

echo "=========================================="
echo "车辆-异质无人机协同配送系统 - Web可视化"
echo "=========================================="
echo ""

# 检查是否在正确的目录
if [ ! -f "app.py" ]; then
    echo "❌ 错误: 请在 web_interface 目录下运行此脚本"
    exit 1
fi

# 检查Flask是否安装
echo "检查依赖..."
if ! python3 -c "import flask" 2>/dev/null; then
    echo "⚠️  Flask未安装，正在安装..."
    pip3 install Flask
fi

# 检查其他依赖
if ! python3 -c "import torch" 2>/dev/null; then
    echo "⚠️  PyTorch未安装，请先安装: pip install torch"
fi

echo ""
echo "✅ 启动Web服务器..."
echo "访问地址: http://localhost:5000"
echo "按 Ctrl+C 停止服务器"
echo ""

# 启动服务器
python3 app.py


