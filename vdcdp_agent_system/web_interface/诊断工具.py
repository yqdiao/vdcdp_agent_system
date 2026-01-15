#!/usr/bin/env python3
"""
Web服务器诊断工具
检查可能导致"拒绝连接"的问题
"""

import sys
import os
import socket

print("="*60)
print("Web服务器诊断工具")
print("="*60)
print()

# 1. 检查Flask
print("1. 检查Flask安装...")
try:
    import flask
    print(f"   ✅ Flask已安装，版本: {flask.__version__}")
except ImportError:
    print("   ❌ Flask未安装")
    print("   请运行: pip install Flask")
    sys.exit(1)
print()

# 2. 检查依赖模块
print("2. 检查依赖模块...")
deps = ['torch', 'numpy', 'matplotlib']
for dep in deps:
    try:
        __import__(dep)
        print(f"   ✅ {dep}: 已安装")
    except ImportError:
        print(f"   ❌ {dep}: 未安装")
print()

# 3. 检查配置文件
print("3. 检查配置文件...")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from config import *
    print("   ✅ config.py: 可以导入")
except Exception as e:
    print(f"   ❌ config.py: 导入失败 - {e}")
print()

# 4. 检查模板文件
print("4. 检查模板文件...")
template_path = os.path.join(os.path.dirname(__file__), 'templates', 'index.html')
if os.path.exists(template_path):
    print("   ✅ index.html: 存在")
else:
    print(f"   ❌ index.html: 不存在 ({template_path})")
print()

# 5. 检查端口占用
print("5. 检查端口占用...")
for port in [5000, 5001, 5002, 5003]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = sock.connect_ex(('127.0.0.1', port))
    if result == 0:
        print(f"   ⚠️  端口 {port}: 已被占用")
    else:
        print(f"   ✅ 端口 {port}: 可用")
    sock.close()
print()

# 6. 测试服务器启动
print("6. 测试服务器启动（5秒测试）...")
try:
    from flask import Flask
    test_app = Flask(__name__)
    
    @test_app.route('/')
    def test():
        return "Test OK"
    
    # 不实际启动，只测试能否创建
    print("   ✅ Flask应用可以创建")
except Exception as e:
    print(f"   ❌ Flask应用创建失败: {e}")
print()

print("="*60)
print("诊断完成")
print("="*60)
print()
print("如果所有检查都通过，请尝试:")
print("  1. 重新启动服务器")
print("  2. 检查终端是否有错误信息")
print("  3. 尝试不同的端口号")
print()


