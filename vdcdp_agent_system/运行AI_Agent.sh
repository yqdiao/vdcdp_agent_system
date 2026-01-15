#!/bin/bash
# AI Agent运行脚本

echo "=========================================="
echo "车辆-异质无人机协同配送 AI Agent"
echo "=========================================="
echo ""

cd "/Users/yuiqin/Desktop/深度学习/vdcdp_agent_system"

# 修复权限
echo "修复权限..."
cd ..
chmod -R u+w .venv/lib/python3.13/site-packages/ 2>/dev/null
cd vdcdp_agent_system
echo "✅ 权限修复完成"
echo ""

# 检查PyTorch
echo "检查PyTorch..."
if ../.venv/bin/python -c "import torch" 2>/dev/null; then
    echo "✅ PyTorch可用"
else
    echo "❌ PyTorch不可用，请先修复权限或重新安装"
    echo ""
    echo "修复权限:"
    echo "  chmod -R u+w ../.venv/lib/python3.13/site-packages/"
    echo ""
    echo "或重新安装:"
    echo "  ../.venv/bin/pip install --force-reinstall torch"
    exit 1
fi
echo ""

# 运行主程序
echo "启动AI Agent..."
echo ""
../.venv/bin/python main.py

