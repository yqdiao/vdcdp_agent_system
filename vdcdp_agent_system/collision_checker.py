"""
碰撞检测模块 - Collision Checker
功能：三维空间格栅化碰撞检测（仅用于无人机，车辆在2D平面无需碰撞检测）
"""

import numpy as np


class CollisionChecker3D:
    """三维碰撞检测器 - 基于曼哈顿距离（仅用于无人机）"""
    
    def __init__(self, d_safe=5.0, grid_resolution=2.5):
        """
        Args:
            d_safe: 安全距离（米）
            grid_resolution: 格栅分辨率（米）
        """
        self.d_safe = d_safe
        self.grid_resolution = grid_resolution
        self.d_safe_grid = int(np.ceil(d_safe / grid_resolution))
        self.occupancy = {}  # {(t, gx, gy, gz): drone_id}
    
    def coord_to_grid(self, coord):
        """将三维坐标转换为格栅索引"""
        return (
            int(coord[0] / self.grid_resolution),
            int(coord[1] / self.grid_resolution),
            int(coord[2] / self.grid_resolution)
        )
    
    def manhattan_distance(self, g1, g2):
        """计算两个格栅的曼哈顿距离"""
        return abs(g1[0] - g2[0]) + abs(g1[1] - g2[1]) + abs(g1[2] - g2[2])
    
    def generate_trajectory(self, start, end, v_drone, dt=1.0):
        """
        生成飞行轨迹（速度分解方法）
        
        Args:
            start: 起点坐标 [x, y, z]
            end: 终点坐标 [x, y, z]
            v_drone: 无人机速度
            dt: 时间步长（秒）
        
        Returns:
            trajectory: [(t_rel, gx, gy, gz), ...] 相对时间和格栅坐标
        """
        dx, dy, dz = end[0] - start[0], end[1] - start[1], end[2] - start[2]
        dist = np.sqrt(dx**2 + dy**2 + dz**2)
        
        if dist < 1e-6:
            return []
        
        T_flight = dist / v_drone
        
        # 速度分量分解（核心创新）
        vx = v_drone * (dx / dist)
        vy = v_drone * (dy / dist)
        vz = v_drone * (dz / dist)
        
        # 采样轨迹点
        trajectory = []
        t = 0.0
        while t <= T_flight:
            x = start[0] + vx * t
            y = start[1] + vy * t
            z = start[2] + vz * t
            gx, gy, gz = self.coord_to_grid([x, y, z])
            trajectory.append((t, (gx, gy, gz)))
            t += dt
        
        return trajectory
    
    def check_collision(self, trajectory, T_start, drone_id):
        """
        检查轨迹是否与已占用空间碰撞
        
        Args:
            trajectory: [(t_rel, (gx, gy, gz)), ...]
            T_start: 起始时间
            drone_id: 当前无人机ID
        
        Returns:
            bool: True表示检测到碰撞
        """
        for t_rel, (gx, gy, gz) in trajectory:
            t_global = int(T_start + t_rel)
            
            # 检查邻域（曼哈顿距离 <= d_safe_grid）
            for dx in range(-self.d_safe_grid, self.d_safe_grid + 1):
                for dy in range(-self.d_safe_grid, self.d_safe_grid + 1):
                    for dz in range(-self.d_safe_grid, self.d_safe_grid + 1):
                        if abs(dx) + abs(dy) + abs(dz) <= self.d_safe_grid:
                            grid_key = (t_global, gx + dx, gy + dy, gz + dz)
                            if grid_key in self.occupancy:
                                occupied_drone = self.occupancy[grid_key]
                                if occupied_drone != drone_id:
                                    return True  # 碰撞!
        return False
    
    def reserve_path(self, trajectory, T_start, drone_id):
        """预留路径占用的时空格栅"""
        for t_rel, (gx, gy, gz) in trajectory:
            t_global = int(T_start + t_rel)
            # 标记中心格栅
            self.occupancy[(t_global, gx, gy, gz)] = drone_id
            # 标记安全缓冲区
            for dx in range(-self.d_safe_grid, self.d_safe_grid + 1):
                for dy in range(-self.d_safe_grid, self.d_safe_grid + 1):
                    for dz in range(-self.d_safe_grid, self.d_safe_grid + 1):
                        if abs(dx) + abs(dy) + abs(dz) <= self.d_safe_grid:
                            grid_key = (t_global, gx + dx, gy + dy, gz + dz)
                            if grid_key not in self.occupancy:
                                self.occupancy[grid_key] = drone_id
    
    def reset(self):
        """重置占用矩阵"""
        self.occupancy = {}

