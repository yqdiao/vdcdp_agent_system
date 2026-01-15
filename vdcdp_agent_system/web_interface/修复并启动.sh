#!/bin/bash
# 修复权限并启动Web服务器

echo "=========================================="
echo "修复权限并启动Web可视化界面"
echo "=========================================="
echo ""

# 修复权限
echo "步骤1: 修复PyTorch权限..."
cd "/Users/yuiqin/Desktop/深度学习"
chmod -R u+w .venv/lib/python3.13/site-packages/ 2>/dev/null
chmod -R u+w .venv/lib/python3.13/site-packages/torch/ 2>/dev/null
echo "✅ 权限修复完成"
echo ""

# 验证PyTorch
echo "步骤2: 验证PyTorch..."
if .venv/bin/python -c "import torch" 2>/dev/null; then
    echo "✅ PyTorch可用"
else
    echo "❌ PyTorch仍有问题，尝试重新安装..."
    echo "   这可能需要几分钟..."
    .venv/bin/pip install --force-reinstall torch torchvision torchaudio > /dev/null 2>&1
    if .venv/bin/python -c "import torch" 2>/dev/null; then
        echo "✅ PyTorch重新安装成功"
    else
        echo "❌ PyTorch安装失败，请手动检查"
        exit 1
    fi
fi
echo ""

# 启动服务器
echo "步骤3: 启动Web服务器..."
echo ""
cd vdcdp_agent_system/web_interface
.venv/bin/python app.py


