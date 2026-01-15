"""
数据生成器 - Data Generator
功能：生成2D和3D顾客节点，自动分类，配置车辆和无人机参数
"""

import numpy as np
import torch


class CustomerClassifier:
    """顾客分类器 - 自动检测2D/3D顾客"""
    
    @staticmethod
    def classify_customers(coords, demands):
        """
        分类顾客为2D（车辆服务）和3D（无人机服务）
        
        Args:
            coords: [n, 3] 或 [n, 2] 坐标数组
            demands: [n] 需求量数组
        
        Returns:
            truck_customers: 2D顾客索引列表
            drone_customers: 3D顾客索引列表
            truck_coords: 2D顾客坐标 [n_truck, 2]
            drone_coords: 3D顾客坐标 [n_drone, 3]
            truck_demands: 2D顾客需求量
            drone_demands: 3D顾客需求量
        """
        n = len(coords)
        
        # 判断坐标维度
        if coords.shape[1] == 2:
            # 如果输入是2D，添加z维度
            coords_3d = np.zeros((n, 3))
            coords_3d[:, :2] = coords
            coords = coords_3d
        
        # 分类：z坐标接近0或很小的为2D顾客（车辆），否则为3D顾客（无人机）
        z_threshold = 1.0  # 高度阈值（米）
        is_2d = np.abs(coords[:, 2]) < z_threshold
        
        truck_indices = np.where(is_2d)[0].tolist()
        drone_indices = np.where(~is_2d)[0].tolist()
        
        # 提取2D顾客坐标（只取XY）
        truck_coords = coords[truck_indices][:, :2] if len(truck_indices) > 0 else np.array([]).reshape(0, 2)
        truck_demands = demands[truck_indices] if len(truck_indices) > 0 else np.array([])
        
        # 提取3D顾客坐标
        drone_coords = coords[drone_indices] if len(drone_indices) > 0 else np.array([]).reshape(0, 3)
        drone_demands = demands[drone_indices] if len(drone_indices) > 0 else np.array([])
        
        return {
            'truck_indices': truck_indices,
            'drone_indices': drone_indices,
            'truck_coords': truck_coords,
            'drone_coords': drone_coords,
            'truck_demands': truck_demands,
            'drone_demands': drone_demands,
        }


class VDCDPDataGenerator:
    """车辆-异质无人机协同配送数据生成器"""
    
    def __init__(self, config):
        """
        Args:
            config: 配置字典
        """
        self.config = config
        self.n_customers = config['n_customers']
        self.K = config['K']
        
        # 车辆参数
        self.C_truck = config['truck_capacity']
        self.v_truck = config['truck_velocity']
        self.D_truck_max = None  # 将在生成时计算
        self.truck_max_distance_factor = config['truck_max_distance_factor']
        
        # 异质无人机参数
        drone_types = config['drone_types']
        self.v_drone = np.array([dt['velocity'] for dt in drone_types[:self.K]])
        self.C_drone = np.array([dt['capacity'] for dt in drone_types[:self.K]])
        self.D_drone_max = np.array([dt['max_range'] for dt in drone_types[:self.K]])
        self.drone_names = [dt['name'] for dt in drone_types[:self.K]]
        
        # 避障参数
        self.d_safe = config['d_safe']
        self.grid_resolution = config['grid_resolution']
        
        # 顾客分类比例
        self.truck_ratio = config.get('truck_customer_ratio', 0.6)
        self.drone_ratio = config.get('drone_customer_ratio', 0.4)
    
    def generate_instance(self, seed=None):
        """
        生成一个配送实例
        
        Returns:
            instance字典，包含：
            - depot: 配送中心坐标 [2] (2D)
            - customers: 所有顾客坐标 [n, 3] (混合2D/3D)
            - demands: 所有顾客需求量 [n]
            - classification: 分类结果
            - truck_config: 车辆配置
            - drone_config: 无人机配置
        """
        if seed is not None:
            np.random.seed(seed)
        
        # 1. 生成depot (2D，在平面上)
        depot = np.array([0.5, 0.5, 0.0])  # z=0表示在地面
        
        # 2. 确定2D和3D顾客数量
        n_truck = int(self.n_customers * self.truck_ratio)
        n_drone = self.n_customers - n_truck
        
        # 3. 生成2D顾客（车辆服务，z=0）
        truck_x = np.random.uniform(*self.config['x_range'], n_truck)
        truck_y = np.random.uniform(*self.config['y_range'], n_truck)
        truck_z = np.zeros(n_truck)  # 2D顾客z坐标为0
        truck_coords = np.stack([truck_x, truck_y, truck_z], axis=1)
        truck_demands = np.random.uniform(*self.config['demand_range'], n_truck)
        
        # 4. 生成3D顾客（无人机服务，z>0）
        drone_x = np.random.uniform(*self.config['x_range'], n_drone)
        drone_y = np.random.uniform(*self.config['y_range'], n_drone)
        drone_z = np.random.uniform(
            self.config['z_min'], 
            self.config['z_max'], 
            n_drone
        )
        drone_coords = np.stack([drone_x, drone_y, drone_z], axis=1)
        drone_demands = np.random.uniform(*self.config['demand_range'], n_drone)
        
        # 5. 合并所有顾客
        all_customers = np.vstack([truck_coords, drone_coords])
        all_demands = np.concatenate([truck_demands, drone_demands])
        
        # 6. 打乱顺序（模拟真实场景）
        indices = np.random.permutation(self.n_customers)
        all_customers = all_customers[indices]
        all_demands = all_demands[indices]
        
        # 7. 分类顾客
        classifier = CustomerClassifier()
        classification = classifier.classify_customers(all_customers, all_demands)
        
        # 8. 计算最大行驶距离
        all_coords_2d = np.vstack([
            depot[:2].reshape(1, -1),
            all_customers[:, :2]  # 只考虑XY平面
        ])
        max_dist_2d = np.max(np.linalg.norm(
            all_coords_2d[:, None, :] - all_coords_2d[None, :, :], axis=2
        ))
        self.D_truck_max = self.truck_max_distance_factor * max_dist_2d * 10  # 转换为km
        
        return {
            'depot': depot,
            'customers': all_customers,
            'demands': all_demands,
            'n_customers': self.n_customers,
            'classification': classification,
            'truck_config': {
                'capacity': self.C_truck,
                'velocity': self.v_truck,
                'max_distance': self.D_truck_max,
            },
            'drone_config': {
                'K': self.K,
                'velocities': self.v_drone,
                'capacities': self.C_drone,
                'max_ranges': self.D_drone_max,
                'names': self.drone_names,
            },
            'collision_config': {
                'd_safe': self.d_safe,
                'grid_resolution': self.grid_resolution,
            }
        }

