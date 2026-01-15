"""
配置文件 - Configuration
功能：定义所有系统配置参数
"""

# 设备配置
DEVICE_CONFIG = {
    'auto_detect': True,  # 自动检测设备
}

# 数据生成配置
DATA_CONFIG = {
    'n_customers': 20,           # 总顾客数量
    'truck_customer_ratio': 0.6, # 车辆服务顾客比例（2D顾客）
    'drone_customer_ratio': 0.4, # 无人机服务顾客比例（3D顾客）
    'x_range': (0, 1),           # X坐标范围
    'y_range': (0, 1),           # Y坐标范围
    'z_min': 20,                 # 无人机顾客最小高度（米）
    'z_max': 80,                 # 无人机顾客最大高度（米）
    'demand_range': (1, 9),      # 需求量范围（kg）
}

# 车辆配置
TRUCK_CONFIG = {
    'capacity': 50.0,            # 容量（kg）
    'velocity': 1.0,             # 速度（归一化）
    'max_distance_factor': 2.0,  # 最大行驶距离因子（×图对角线）
}

# 异质无人机配置
DRONE_CONFIG = {
    'K': 3,  # 无人机数量
    'types': [
        {
            'name': 'Fast Type',
            'velocity': 2.5,
            'capacity': 5.0,     # kg
            'max_range': 30.0,   # km
        },
        {
            'name': 'Standard Type',
            'velocity': 1.5,
            'capacity': 10.0,    # kg
            'max_range': 20.0,   # km
        },
        {
            'name': 'Heavy Type',
            'velocity': 1.0,
            'capacity': 20.0,    # kg
            'max_range': 15.0,   # km
        },
    ]
}

# 碰撞检测配置
COLLISION_CONFIG = {
    'd_safe': 5.0,               # 安全距离（米）
    'grid_resolution': 2.5,      # 格栅分辨率（米）
    'time_step': 1.0,            # 时间步长（秒）
}

# 模型配置
MODEL_CONFIG = {
    'd_model': 128,
    'nhead': 8,
    'num_layers': 3,
    'dim_feedforward': 512,
    'gnn_num_layers': 3,
    'gnn_num_heads': 4,
    'demand_embed_dim': 16,
    'state_embed_dim': 8,
}

# 训练配置
TRAINING_CONFIG = {
    'learning_rate': 1e-4,
    'num_epochs': 50,
    'batch_size': 4,
    'grad_clip': 1.0,
    'optimizer': 'Adam',
    'optimizer_params': {
        'betas': (0.9, 0.999),
    }
}

# 输出配置
OUTPUT_CONFIG = {
    'output_dir': 'vdcdp_demo_output',
    'save_images': True,
    'image_dpi': 300,
}

