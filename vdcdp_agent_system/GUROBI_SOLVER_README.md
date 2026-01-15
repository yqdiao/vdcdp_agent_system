# VDCDP MIQCP模型 - Gurobi求解器使用说明

## 概述

本目录包含车辆-异质无人机三维协同配送问题（VDCDP）的完整MIQCP（混合整数二阶锥规划）数学建模和Gurobi求解器实现。

## 文件说明

1. **VDCDP_MIQCP_Model.tex**: 完整的MIQCP数学建模文档（LaTeX格式）
2. **gurobi_solver.py**: Gurobi求解器实现
3. **GUROBI_SOLVER_README.md**: 本文件

## 安装要求

### 1. 安装Gurobi

#### 方法1：使用pip安装（推荐）

```bash
pip install gurobipy
```

#### 方法2：从官网下载

1. 访问 [Gurobi官网](https://www.gurobi.com/downloads/)
2. 注册账号并获取学术许可证（免费）或商业许可证
3. 下载并安装Gurobi Optimizer
4. 安装Python接口：`pip install gurobipy`

### 2. 获取许可证

#### 学术许可证（免费）

1. 访问 [Gurobi学术许可证申请页面](https://www.gurobi.com/academia/academic-program-and-licenses/)
2. 使用.edu邮箱注册
3. 获取许可证密钥
4. 运行以下命令激活：

```bash
grbgetkey YOUR_LICENSE_KEY
```

#### 商业许可证

需要购买商业许可证。

### 3. 验证安装

```python
import gurobipy as gp
print("Gurobi version:", gp.gurobi.version())
```

## 使用方法

### 基本使用

```python
from data_generator import VDCDPDataGenerator
from gurobi_solver import VDCDPMIQCPSolver
from config import DATA_CONFIG, TRUCK_CONFIG, DRONE_CONFIG

# 1. 生成问题实例
config = {
    'n_customers': 10,  # 顾客数量
    'K': 2,  # 无人机数量
    'truck_customer_ratio': 0.6,
    'drone_customer_ratio': 0.4,
    'truck_capacity': 50.0,
    'truck_velocity': 1.0,
    'truck_max_distance_factor': 2.0,
    'drone_types': DRONE_CONFIG['types'],
    'd_safe': 5.0,
    'grid_resolution': 2.5,
}

data_gen = VDCDPDataGenerator(config)
instance = data_gen.generate_instance(seed=42)

# 2. 创建求解器
solver = VDCDPMIQCPSolver(instance, time_limit=300)  # 时间限制300秒

# 3. 构建模型
solver.build_model()

# 4. 求解
success = solver.solve()

# 5. 提取解
if success:
    solution = solver._extract_solution()
    print(f"最优目标值: {solution['objective']:.4f}")
    print(f"车辆路径: {solution['truck_path']}")
```

### 运行测试

```bash
cd vdcdp_agent_system
python gurobi_solver.py
```

## 模型特点

### 1. MIQCP模型

- **整数变量**：路径选择变量（二进制）
- **连续变量**：距离、时间、负载变量
- **二阶锥约束（SOC）**：用于精确表示欧几里得距离

### 2. 凸优化

本MIQCP模型是**凸优化问题**，因为：
- 目标函数是线性的（凸的）
- 所有线性约束定义凸集
- 二阶锥约束是凸的

**优势**：
- Gurobi可以保证找到全局最优解（在给定时间内）
- 求解效率高

### 3. 模型规模

对于$n=10$，$K=2$的小规模问题：
- **二进制变量**：约500个
- **连续变量**：约400个
- **约束数量**：约2000个
- **求解时间**：通常几分钟内

对于$n=20$，$K=3$的中等规模问题：
- **二进制变量**：约1700个
- **连续变量**：约1650个
- **约束数量**：约6000个
- **求解时间**：可能需要几十分钟到几小时

## 模型验证

### 验证步骤

1. **检查模型构建**：确保所有变量和约束都正确添加
2. **检查可行性**：确保模型有可行解
3. **检查最优性**：验证找到的解是否满足所有约束
4. **检查目标值**：验证目标值是否合理

### 常见问题

#### 1. 模型不可行（INFEASIBLE）

**可能原因**：
- 距离限制过小
- 容量限制过小
- 约束冲突

**解决方法**：
- 增加最大距离限制
- 增加容量限制
- 检查约束逻辑

#### 2. 求解时间过长

**可能原因**：
- 问题规模过大
- 约束过紧

**解决方法**：
- 减小问题规模（减少顾客数量）
- 放宽约束
- 增加时间限制
- 使用启发式方法获得初始解

#### 3. 内存不足

**可能原因**：
- 问题规模过大
- Gurobi内存限制

**解决方法**：
- 减小问题规模
- 增加系统内存
- 使用Gurobi的分布式求解

## 输出说明

### 求解状态

- **OPTIMAL**: 找到最优解
- **TIME_LIMIT**: 达到时间限制，返回当前最佳解
- **INFEASIBLE**: 模型不可行
- **UNBOUNDED**: 模型无界（不应该出现）

### 解信息

- **目标值（总距离）**：车辆和所有无人机的总配送距离
- **求解时间**：Gurobi求解时间（秒）
- **节点数**：分支定界树中的节点数
- **间隙**：当前解与下界之间的相对间隙（%）

### 路径输出

- **车辆路径**：车辆访问的节点序列（从depot开始和结束）
- **无人机路径**：每架无人机访问的节点序列（从发射点开始，到收集点结束）

## 性能优化建议

### 1. 预处理

- 固定变量：根据2D/3D分类，提前固定某些变量为0
- 变量消除：对于不可能访问的弧，提前消除

### 2. 参数调优

```python
solver.model.setParam('MIPGap', 0.01)  # 设置最优性间隙为1%
solver.model.setParam('Threads', 4)    # 使用4个线程
solver.model.setParam('Presolve', 2)    # 积极预处理
```

### 3. 初始解

可以提供初始解来加速求解：

```python
# 设置初始解（示例）
for i, j in truck_path_arcs:
    solver.x_truck[i, j].Start = 1
```

## 与强化学习方法对比

| 特性 | MIQCP (Gurobi) | 强化学习 (REINFORCE) |
|------|----------------|---------------------|
| 最优性 | 全局最优 | 局部最优（可能） |
| 求解时间 | 可能较长（大规模） | 训练时间长，推理快 |
| 可扩展性 | 受限于问题规模 | 可扩展到大规模问题 |
| 适用场景 | 小到中等规模精确求解 | 大规模启发式求解 |

## 参考文献

1. Gurobi Optimization, LLC. "Gurobi Optimizer Reference Manual." 2023.
2. Lobo, M. S., et al. "Applications of second-order cone programming." Linear algebra and its applications 284.1-3 (1998): 193-228.
3. VDCDP问题定义文档：`问题定义与实现说明.tex`

## 联系与支持

如有问题，请参考：
- Gurobi文档：https://www.gurobi.com/documentation/
- Gurobi论坛：https://support.gurobi.com/

