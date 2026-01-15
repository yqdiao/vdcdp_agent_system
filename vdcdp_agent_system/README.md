# 车辆-异质无人机三维协同配送系统

## 📁 文件结构说明

```
vdcdp_agent_system/
├── __init__.py              # 包初始化文件
├── config.py                # 配置文件：所有系统参数配置
├── data_generator.py         # 数据生成器：生成2D/3D混合顾客，自动分类
├── collision_checker.py      # 碰撞检测模块：三维空间格栅化碰撞检测（仅无人机）
├── models.py                 # 模型定义：GNN、Transformer、解码器、完整Agent
├── trainer.py                # 训练器：REINFORCE训练循环
├── utils.py                  # 工具函数：可视化、设备检测
├── main.py                   # 主程序：整合所有模块，运行训练和测试
└── README.md                 # 本文件
```

## 📋 各文件功能详解

### 1. `config.py` - 配置文件
**功能**：集中管理所有系统配置参数
- 设备配置
- 数据生成配置（顾客数量、2D/3D比例等）
- 车辆配置（容量、速度、最大距离）
- 异质无人机配置（3种类型：快速型、标准型、重载型）
- 碰撞检测配置（安全距离、格栅分辨率）
- 模型配置（维度、层数、注意力头数等）
- 训练配置（学习率、epoch数、批次大小）
- 输出配置（输出文件夹、图像DPI）

### 2. `data_generator.py` - 数据生成器
**功能**：生成配送实例，自动分类2D/3D顾客
- `CustomerClassifier`类：自动检测和分类顾客
  - 2D顾客：z坐标接近0，由车辆服务（地面配送）
  - 3D顾客：z坐标>0，由无人机服务（空中配送）
- `VDCDPDataGenerator`类：生成完整配送实例
  - 生成depot（配送中心，2D）
  - 生成2D顾客（车辆服务）
  - 生成3D顾客（无人机服务）
  - 自动分类和打乱顺序
  - 计算最大行驶距离

### 3. `collision_checker.py` - 碰撞检测模块
**功能**：三维空间碰撞检测（仅用于无人机）
- `CollisionChecker3D`类：
  - 三维空间格栅化
  - 速度分解方法（将速度分解到X、Y、Z轴）
  - 曼哈顿距离碰撞检测
  - 时空占用矩阵管理
  - 路径预留和碰撞检查

### 4. `models.py` - 模型定义
**功能**：定义所有神经网络模型
- `GNNEncoder3D`：GNN编码器
  - 提取混合2D/3D空间结构特征
  - 使用MultiheadAttention模拟GAT
- `TransformerEncoder`：Transformer编码器
  - 全局特征提取
  - 多层多头注意力
- `AttentionDecoder`：注意力解码器
  - 区分2D/3D顾客
  - 分别计算车辆和无人机的节点分数
  - 双归一化策略
- `VDCDPAgent`：完整Agent模型
  - 整合所有组件
  - 支持2D/3D混合顾客编码

### 5. `trainer.py` - 训练器
**功能**：REINFORCE训练循环
- `VDCDPTrainer`类：
  - 训练步骤执行
  - 奖励计算（基于总距离）
  - 贪婪解码（区分2D/3D顾客）
  - 策略梯度优化
  - 训练历史记录

### 6. `utils.py` - 工具函数
**功能**：辅助功能
- `get_device()`：自动检测可用设备（MPS/CUDA/CPU）
- `visualize_solution()`：三维可视化
  - 车辆路径在2D平面（绿色实线）
  - 无人机路径在3D空间（虚线）
  - 2D顾客用蓝色圆点标记
  - 3D顾客用红色三角标记
- `plot_training_history()`：绘制训练曲线

### 7. `main.py` - 主程序
**功能**：整合所有模块，运行完整流程
- 加载配置
- 初始化数据生成器、模型、训练器
- 执行训练循环
- 测试实例生成
- 结果可视化
- 输出文件保存

## 🚀 快速开始

### 安装依赖

```bash
pip install torch torchvision torchaudio numpy matplotlib
```

### 运行

```bash
cd vdcdp_agent_system
python main.py
```

## 🎯 核心特性

1. **自动2D/3D顾客分类**
   - 2D顾客（z≈0）：由车辆服务，路径在XY平面
   - 3D顾客（z>0）：由无人机服务，路径在三维空间

2. **异质无人机系统**
   - 快速型：速度快、容量小、续航长
   - 标准型：速度和容量平衡
   - 重载型：速度慢、容量大、续航短

3. **碰撞检测**
   - 仅用于无人机（车辆在2D平面无需碰撞检测）
   - 三维空间格栅化
   - 曼哈顿距离检测

4. **混合架构**
   - GNN：提取空间结构特征
   - Transformer：全局特征提取
   - 注意力解码：序列决策

## ⚙️ 配置修改

修改 `config.py` 中的参数：

```python
# 修改顾客数量和比例
DATA_CONFIG = {
    'n_customers': 30,           # 总顾客数
    'truck_customer_ratio': 0.7, # 车辆服务比例
    'drone_customer_ratio': 0.3, # 无人机服务比例
}

# 修改训练参数
TRAINING_CONFIG = {
    'num_epochs': 100,  # 训练轮数
    'batch_size': 8,   # 批次大小
}
```

## 📊 输出文件

运行后，所有输出保存在 `vdcdp_demo_output/` 文件夹：

- `vdcdp_solution_3d.png`：三维可视化图
  - 绿色实线：车辆路径（2D平面）
  - 虚线：无人机路径（3D空间）
  - 蓝色圆点：2D顾客
  - 红色三角：3D顾客

- `vdcdp_training_curves.png`：训练曲线
  - 损失曲线
  - 总距离曲线

## 🔍 技术细节

### 顾客分类逻辑

```python
# z坐标 < 1.0米 -> 2D顾客（车辆服务）
# z坐标 >= 1.0米 -> 3D顾客（无人机服务）
z_threshold = 1.0
is_2d = np.abs(coords[:, 2]) < z_threshold
```

### 路径规划

- **车辆**：只在XY平面移动，z坐标固定为0
- **无人机**：在三维空间移动，需要考虑高度变化

### 碰撞检测

- 仅对无人机进行碰撞检测
- 车辆在2D平面，不存在高度冲突
- 使用曼哈顿距离提高计算效率

## 📚 参考文档

- `多无人机避障路径协同_重组版.tex`：完整技术文档
- `车辆-无人机GNN+transformer求解架构.tex`：架构设计

## 💡 扩展方向

- 动态顾客分类（根据需求量和距离）
- 多车辆车队
- 时间窗约束
- 实时路径调整

---

**版本**: 1.0.0  
**创建时间**: 2024  
**基于**: LaTeX文档《多无人机避障路径协同_重组版.tex》


