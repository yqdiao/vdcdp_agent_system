#!/bin/bash
# Web可视化界面启动脚本

echo "=========================================="
echo "启动Web可视化界面"
echo "=========================================="
echo ""

cd "/Users/yuiqin/Desktop/深度学习/vdcdp_agent_system/web_interface"

# 修复权限（如果需要）
echo "检查环境..."
cd ../..
chmod -R u+w .venv/lib/python3.13/site-packages/ 2>/dev/null
cd vdcdp_agent_system/web_interface

# 检查Flask
if ! ../../.venv/bin/python -c "import flask" 2>/dev/null; then
    echo "⚠️  Flask未安装，正在安装..."
    ../../.venv/bin/pip install Flask
fi

echo ""
echo "✅ 启动Web服务器..."
echo ""

# 启动服务器
../../.venv/bin/python app.py


