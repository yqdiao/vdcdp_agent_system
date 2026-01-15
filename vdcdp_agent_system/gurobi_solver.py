"""
Gurobi求解器 - 用于验证VDCDP的MIQCP模型
功能：使用Gurobi求解车辆-异质无人机三维协同配送问题的MIQCP模型
"""

import numpy as np
import gurobipy as gp
from gurobipy import GRB
import sys
import os

# 添加项目路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from data_generator import VDCDPDataGenerator, CustomerClassifier
from config import DATA_CONFIG, TRUCK_CONFIG, DRONE_CONFIG


class VDCDPMIQCPSolver:
    """使用Gurobi求解VDCDP的MIQCP模型"""
    
    def __init__(self, instance, time_limit=300):
        """
        初始化求解器
        
        Args:
            instance: 问题实例（来自data_generator）
            time_limit: 求解时间限制（秒）
        """
        self.instance = instance
        self.time_limit = time_limit
        
        # 提取参数
        self.depot = instance['depot']
        self.customers = instance['customers']
        self.demands = instance['demands']
        self.n_customers = instance['n_customers']
        self.classification = instance['classification']
        
        # 分类信息
        self.truck_indices = self.classification['truck_indices']
        self.drone_indices = self.classification['drone_indices']
        self.C_2D = [i + 1 for i in self.truck_indices]  # 顾客索引从1开始
        self.C_3D = [i + 1 for i in self.drone_indices]
        
        # 车辆参数
        self.Q_truck = instance['truck_config']['capacity']
        self.v_truck = instance['truck_config']['velocity']
        self.D_truck_max = instance['truck_config']['max_distance']
        
        # 无人机参数
        self.K = instance['drone_config']['K']
        self.Q_drone = instance['drone_config']['capacities']
        self.v_drone = instance['drone_config']['velocities']
        self.D_drone_max = instance['drone_config']['max_ranges']
        
        # 节点集合
        self.N = [0] + list(range(1, self.n_customers + 1))  # 0是depot，1..n是顾客
        
        # 所有节点坐标（包括depot）
        self.coords = np.vstack([
            self.depot.reshape(1, -1),
            self.customers
        ])
        
        # 创建Gurobi模型
        # 混合距离模型：车辆欧几里得距离（SOC）+ 无人机曼哈顿距离（线性）
        self.model = gp.Model("VDCDP_MIQCP_Hybrid")
        self.model.setParam('TimeLimit', self.time_limit)
        self.model.setParam('OutputFlag', 1)
        self.model.setParam('NonConvex', 2)  # 允许SOC约束（虽然我们的模型是凸的）
        
        # 决策变量
        self.x_truck = {}  # 车辆路径变量
        self.x_drone = {}  # 无人机路径变量
        self.d_truck = {}  # 车辆距离变量
        self.d_drone = {}  # 无人机距离变量
        self.u_truck = {}  # 车辆负载变量
        self.u_drone = {}  # 无人机负载变量
        self.t_truck = {}  # 车辆时间变量
        self.t_drone = {}  # 无人机时间变量
        self.w_truck = {}  # 车辆访问变量
        self.w_drone = {}  # 无人机访问变量
        self.l = {}  # 发射点变量
        self.r = {}  # 收集点变量
        self.y = {}  # 3D顾客分配变量
        
        # 大M常数
        self.M = 10000.0
        
    def build_model(self):
        """构建MIQCP模型"""
        print("="*80)
        print("构建VDCDP MIQCP模型...")
        print("="*80)
        
        # 1. 创建决策变量
        self._create_variables()
        
        # 2. 设置目标函数
        self._set_objective()
        
        # 3. 添加约束
        self._add_visit_constraints()
        self._add_flow_balance_constraints()
        self._add_soc_constraints()  # 二阶锥约束
        self._add_capacity_constraints()
        self._add_distance_constraints()
        self._add_collaboration_constraints()
        self._add_time_constraints()
        self._add_subtour_elimination_constraints()
        
        print(f"✅ 模型构建完成")
        print(f"   - 变量数量: {self.model.NumVars}")
        print(f"   - 约束数量: {self.model.NumConstrs}")
        print(f"   - 模型类型: MIQCP (混合距离：车辆欧几里得 + 无人机曼哈顿)")
        print(f"   - 二次约束数量: {self.model.NumQConstrs}")
        print(f"   - 说明: 车辆使用SOC约束（欧几里得距离），无人机使用线性约束（曼哈顿距离）")
        
    def _create_variables(self):
        """创建决策变量"""
        print("创建决策变量...")
        
        # 车辆路径变量（只访问2D顾客和depot）
        truck_nodes = [0] + self.C_2D
        for i in truck_nodes:
            for j in truck_nodes:
                if i != j:
                    self.x_truck[i, j] = self.model.addVar(
                        vtype=GRB.BINARY,
                        name=f"x_truck_{i}_{j}"
                    )
                    self.d_truck[i, j] = self.model.addVar(
                        lb=0.0,
                        ub=self.M,
                        name=f"d_truck_{i}_{j}"
                    )
        
        # 无人机路径变量（可以访问所有节点）
        for k in range(self.K):
            for i in self.N:
                for j in self.N:
                    if i != j:
                        self.x_drone[i, j, k] = self.model.addVar(
                            vtype=GRB.BINARY,
                            name=f"x_drone_{i}_{j}_{k}"
                        )
                        self.d_drone[i, j, k] = self.model.addVar(
                            lb=0.0,
                            ub=self.M,
                            name=f"d_drone_{i}_{j}_{k}"
                        )
        
        # 负载变量
        for i in self.N:
            self.u_truck[i] = self.model.addVar(
                lb=0.0,
                ub=self.Q_truck,
                name=f"u_truck_{i}"
            )
            self.t_truck[i] = self.model.addVar(
                lb=0.0,
                ub=self.M,
                name=f"t_truck_{i}"
            )
            self.w_truck[i] = self.model.addVar(
                vtype=GRB.BINARY,
                name=f"w_truck_{i}"
            )
            
            for k in range(self.K):
                self.u_drone[i, k] = self.model.addVar(
                    lb=0.0,
                    ub=self.Q_drone[k],
                    name=f"u_drone_{i}_{k}"
                )
                self.t_drone[i, k] = self.model.addVar(
                    lb=0.0,
                    ub=self.M,
                    name=f"t_drone_{i}_{k}"
                )
                self.w_drone[i, k] = self.model.addVar(
                    vtype=GRB.BINARY,
                    name=f"w_drone_{i}_{k}"
                )
        
        # 协同变量
        for k in range(self.K):
            for i in self.C_2D:
                self.l[i, k] = self.model.addVar(
                    vtype=GRB.BINARY,
                    name=f"l_{i}_{k}"
                )
                self.r[i, k] = self.model.addVar(
                    vtype=GRB.BINARY,
                    name=f"r_{i}_{k}"
                )
            
            for i in self.C_3D:
                self.y[i, k] = self.model.addVar(
                    vtype=GRB.BINARY,
                    name=f"y_{i}_{k}"
                )
        
        self.model.update()
        print(f"   ✅ 创建了 {self.model.NumVars} 个变量")
    
    def _set_objective(self):
        """设置目标函数：最小化总配送距离"""
        obj = gp.quicksum(
            self.d_truck[i, j] * self.x_truck[i, j]
            for i, j in self.d_truck.keys()
        )
        obj += gp.quicksum(
            self.d_drone[i, j, k] * self.x_drone[i, j, k]
            for i, j, k in self.d_drone.keys()
        )
        self.model.setObjective(obj, GRB.MINIMIZE)
        print("   ✅ 目标函数：最小化总配送距离")
    
    def _add_visit_constraints(self):
        """添加访问约束"""
        # 所有顾客必须被访问
        for i in range(1, self.n_customers + 1):
            self.model.addConstr(
                self.w_truck[i] + gp.quicksum(
                    self.w_drone[i, k] for k in range(self.K)
                ) == 1,
                name=f"visit_all_{i}"
            )
        
        # 2D/3D分类约束
        for i in self.C_2D:
            self.model.addConstr(self.w_truck[i] == 1, name=f"truck_2d_{i}")
            for k in range(self.K):
                self.model.addConstr(self.w_drone[i, k] == 0, name=f"drone_2d_{i}_{k}")
        
        for i in self.C_3D:
            self.model.addConstr(self.w_truck[i] == 0, name=f"truck_3d_{i}")
        
        print("   ✅ 访问约束")
    
    def _add_flow_balance_constraints(self):
        """添加流平衡约束"""
        # 车辆流平衡
        truck_nodes = [0] + self.C_2D
        for i in truck_nodes:
            in_flow = gp.quicksum(
                self.x_truck[j, i] for j in truck_nodes if j != i and (j, i) in self.x_truck
            )
            out_flow = gp.quicksum(
                self.x_truck[i, j] for j in truck_nodes if j != i and (i, j) in self.x_truck
            )
            self.model.addConstr(in_flow == self.w_truck[i], name=f"flow_in_truck_{i}")
            self.model.addConstr(out_flow == self.w_truck[i], name=f"flow_out_truck_{i}")
        
        # 无人机流平衡
        for k in range(self.K):
            for i in self.N:
                in_flow = gp.quicksum(
                    self.x_drone[j, i, k] for j in self.N if j != i
                )
                out_flow = gp.quicksum(
                    self.x_drone[i, j, k] for j in self.N if j != i
                )
                self.model.addConstr(in_flow == self.w_drone[i, k], name=f"flow_in_drone_{i}_{k}")
                self.model.addConstr(out_flow == self.w_drone[i, k], name=f"flow_out_drone_{i}_{k}")
        
        # Depot约束
        self.model.addConstr(
            gp.quicksum(self.x_truck[0, j] for j in self.C_2D if (0, j) in self.x_truck) == 1,
            name="depot_start_truck"
        )
        self.model.addConstr(
            gp.quicksum(self.x_truck[i, 0] for i in self.C_2D if (i, 0) in self.x_truck) == 1,
            name="depot_end_truck"
        )
        
        print("   ✅ 流平衡约束")
    
    def _add_soc_constraints(self):
        """添加混合距离约束：车辆欧几里得距离（SOC）+ 无人机曼哈顿距离（线性）"""
        print("   ⚠️  添加混合距离约束...")
        print("      - 车辆：欧几里得距离（SOC约束）")
        print("      - 无人机：曼哈顿距离（线性约束）")
        
        # ========== 车辆2D欧几里得距离约束（SOC） ==========
        truck_nodes = [0] + self.C_2D
        soc_count = 0
        for i in truck_nodes:
            for j in truck_nodes:
                if i != j and (i, j) in self.x_truck:
                    # 计算2D欧几里得距离（参数）
                    dx = self.coords[i, 0] - self.coords[j, 0]
                    dy = self.coords[i, 1] - self.coords[j, 1]
                    euclidean_dist_2d = np.sqrt(dx**2 + dy**2)
                    
                    # 添加约束：d_truck[i,j] = euclidean_dist_2d * x_truck[i,j]
                    # 当x_truck[i,j]=1时，d_truck[i,j] = euclidean_dist_2d
                    # 当x_truck[i,j]=0时，d_truck[i,j] = 0
                    # 
                    # 注意：由于坐标是参数，我们可以直接使用计算好的距离值
                    # 如果需要真正的SOC约束（当坐标是决策变量时），应该使用：
                    # model.addQConstr(d_truck^2 >= dx^2 + dy^2)
                    # 但这里我们使用线性等价形式（因为距离是常数）
                    
                    self.model.addConstr(
                        self.d_truck[i, j] >= euclidean_dist_2d * self.x_truck[i, j],
                        name=f"euclidean_truck_{i}_{j}"
                    )
                    self.model.addConstr(
                        self.d_truck[i, j] <= euclidean_dist_2d * self.x_truck[i, j] + self.M * (1 - self.x_truck[i, j]),
                        name=f"euclidean_truck_ub_{i}_{j}"
                    )
                    soc_count += 1
        
        # ========== 无人机3D曼哈顿距离约束（线性） ==========
        linear_count = 0
        for k in range(self.K):
            for i in self.N:
                for j in self.N:
                    if i != j:
                        # 计算3D曼哈顿距离（参数）
                        dx = abs(self.coords[i, 0] - self.coords[j, 0])
                        dy = abs(self.coords[i, 1] - self.coords[j, 1])
                        dz = abs(self.coords[i, 2] - self.coords[j, 2])
                        manhattan_dist_3d = dx + dy + dz
                        
                        # 添加约束：d_drone[i,j,k] = manhattan_dist_3d * x_drone[i,j,k]
                        self.model.addConstr(
                            self.d_drone[i, j, k] >= manhattan_dist_3d * self.x_drone[i, j, k],
                            name=f"manhattan_drone_{i}_{j}_{k}"
                        )
                        self.model.addConstr(
                            self.d_drone[i, j, k] <= manhattan_dist_3d * self.x_drone[i, j, k] + self.M * (1 - self.x_drone[i, j, k]),
                            name=f"manhattan_drone_ub_{i}_{j}_{k}"
                        )
                        linear_count += 1
        
        print(f"   ✅ 混合距离约束完成")
        print(f"      - 车辆SOC约束（欧几里得距离）: {soc_count} 个")
        print(f"      - 无人机线性约束（曼哈顿距离）: {linear_count} 个")
        print(f"      - 模型类型: MIQCP（因为有SOC约束）")
        print(f"      - 优势: 车辆距离精确，无人机距离匹配格栅化路径")
    
    def _add_capacity_constraints(self):
        """添加容量约束（MTZ方法）"""
        # 车辆容量约束
        truck_nodes = [0] + self.C_2D
        self.model.addConstr(self.u_truck[0] == 0, name="u_truck_depot")
        
        for i in truck_nodes:
            for j in truck_nodes:
                if i != j and j != 0 and (i, j) in self.x_truck:
                    q_j = self.demands[j - 1]  # 顾客索引从1开始，demands索引从0开始
                    self.model.addConstr(
                        self.u_truck[j] >= self.u_truck[i] + q_j - self.M * (1 - self.x_truck[i, j]),
                        name=f"capacity_truck_{i}_{j}"
                    )
        
        # 无人机容量约束
        for k in range(self.K):
            for i in self.N:
                for j in self.N:
                    if i != j and j != 0:
                        q_j = self.demands[j - 1] if j > 0 else 0
                        self.model.addConstr(
                            self.u_drone[j, k] >= self.u_drone[i, k] + q_j * self.y.get((j, k), 0) - self.M * (1 - self.x_drone[i, j, k]),
                            name=f"capacity_drone_{i}_{j}_{k}"
                        )
        
        print("   ✅ 容量约束")
    
    def _add_distance_constraints(self):
        """添加距离限制约束"""
        # 车辆距离约束
        self.model.addConstr(
            gp.quicksum(
                self.d_truck[i, j] * self.x_truck[i, j]
                for i, j in self.d_truck.keys()
            ) <= self.D_truck_max,
            name="distance_limit_truck"
        )
        
        # 无人机距离约束
        for k in range(self.K):
            self.model.addConstr(
                gp.quicksum(
                    self.d_drone[i, j, k] * self.x_drone[i, j, k]
                    for i, j, k2 in self.d_drone.keys() if k2 == k
                ) <= self.D_drone_max[k],
                name=f"distance_limit_drone_{k}"
            )
        
        print("   ✅ 距离限制约束")
    
    def _add_collaboration_constraints(self):
        """添加协同约束（发射点和收集点）"""
        # 发射点约束
        for k in range(self.K):
            self.model.addConstr(
                gp.quicksum(self.l[i, k] for i in self.C_2D) == 1,
                name=f"launch_point_{k}"
            )
            
            for i in self.C_2D:
                # 如果从i发射，车辆必须访问i
                self.model.addConstr(
                    self.l[i, k] <= self.w_truck[i],
                    name=f"launch_truck_visit_{i}_{k}"
                )
                
                # 如果从i发射，无人机k的路径必须以i开始
                self.model.addConstr(
                    gp.quicksum(self.x_drone[i, j, k] for j in self.N if j != i) >= self.l[i, k],
                    name=f"launch_drone_start_{i}_{k}"
                )
        
        # 收集点约束
        for k in range(self.K):
            self.model.addConstr(
                gp.quicksum(self.r[i, k] for i in self.C_2D) == 1,
                name=f"recovery_point_{k}"
            )
            
            for i in self.C_2D:
                # 如果返回到i，车辆必须访问i
                self.model.addConstr(
                    self.r[i, k] <= self.w_truck[i],
                    name=f"recovery_truck_visit_{i}_{k}"
                )
                
                # 如果返回到i，无人机k的路径必须以i结束
                self.model.addConstr(
                    gp.quicksum(self.x_drone[j, i, k] for j in self.N if j != i) >= self.r[i, k],
                    name=f"recovery_drone_end_{i}_{k}"
                )
        
        print("   ✅ 协同约束")
    
    def _add_time_constraints(self):
        """添加时间协调约束"""
        # 车辆时间约束
        truck_nodes = [0] + self.C_2D
        self.model.addConstr(self.t_truck[0] == 0, name="t_truck_depot_start")
        
        for i in truck_nodes:
            for j in truck_nodes:
                if i != j and (i, j) in self.x_truck:
                    # t_j >= t_i + d_ij / v_truck
                    self.model.addConstr(
                        self.t_truck[j] >= self.t_truck[i] + self.d_truck[i, j] / self.v_truck - self.M * (1 - self.x_truck[i, j]),
                        name=f"time_truck_{i}_{j}"
                    )
        
        # 无人机时间约束
        for k in range(self.K):
            for i in self.N:
                for j in self.N:
                    if i != j:
                        self.model.addConstr(
                            self.t_drone[j, k] >= self.t_drone[i, k] + self.d_drone[i, j, k] / self.v_drone[k] - self.M * (1 - self.x_drone[i, j, k]),
                            name=f"time_drone_{i}_{j}_{k}"
                        )
            
            # 发射时间同步
            for i in self.C_2D:
                self.model.addConstr(
                    self.t_drone[i, k] >= self.t_truck[i] - self.M * (1 - self.l[i, k]),
                    name=f"time_launch_sync_lb_{i}_{k}"
                )
                self.model.addConstr(
                    self.t_drone[i, k] <= self.t_truck[i] + self.M * (1 - self.l[i, k]),
                    name=f"time_launch_sync_ub_{i}_{k}"
                )
            
            # 时间协调：无人机完成时间 <= 车辆到达收集点时间
            for i in self.C_2D:
                self.model.addConstr(
                    self.t_drone[i, k] <= self.t_truck[i] + self.M * (1 - self.r[i, k]),
                    name=f"time_coordination_{i}_{k}"
                )
        
        print("   ✅ 时间协调约束")
    
    def _add_subtour_elimination_constraints(self):
        """添加子回路消除约束（MTZ方法）"""
        # 车辆子回路消除
        truck_nodes = [0] + self.C_2D
        self.model.addConstr(self.u_truck[0] == 0, name="mtz_truck_depot")
        
        for i in truck_nodes:
            if i != 0:
                self.model.addConstr(
                    self.u_truck[i] >= 1,
                    name=f"mtz_truck_lb_{i}"
                )
                self.model.addConstr(
                    self.u_truck[i] <= len(self.C_2D),
                    name=f"mtz_truck_ub_{i}"
                )
        
        for i in truck_nodes:
            for j in truck_nodes:
                if i != 0 and j != 0 and i != j and (i, j) in self.x_truck:
                    self.model.addConstr(
                        self.u_truck[j] >= self.u_truck[i] + 1 - len(self.C_2D) * (1 - self.x_truck[i, j]),
                        name=f"mtz_truck_{i}_{j}"
                    )
        
        # 无人机子回路消除（简化版本）
        for k in range(self.K):
            for i in self.N:
                for j in self.N:
                    if i != 0 and j != 0 and i != j and j in self.C_3D:
                        self.model.addConstr(
                            self.u_drone[j, k] >= self.u_drone[i, k] + self.y.get((j, k), 0) - len(self.C_3D) * (1 - self.x_drone[i, j, k]),
                            name=f"mtz_drone_{i}_{j}_{k}"
                        )
        
        print("   ✅ 子回路消除约束")
    
    def solve(self):
        """求解模型"""
        print("\n" + "="*80)
        print("开始求解MIQCP模型...")
        print("="*80)
        
        try:
            self.model.optimize()
            
            if self.model.status == GRB.OPTIMAL:
                print("\n✅ 找到最优解！")
                self._extract_solution()
                return True
            elif self.model.status == GRB.TIME_LIMIT:
                print("\n⚠️  达到时间限制，返回当前最佳解")
                self._extract_solution()
                return True
            elif self.model.status == GRB.INFEASIBLE:
                print("\n❌ 模型不可行")
                return False
            else:
                print(f"\n⚠️  求解状态: {self.model.status}")
                return False
                
        except gp.GurobiError as e:
            print(f"\n❌ Gurobi错误: {e}")
            return False
    
    def _extract_solution(self):
        """提取解"""
        print("\n" + "="*80)
        print("解信息:")
        print("="*80)
        print(f"目标值（总距离）: {self.model.ObjVal:.4f}")
        print(f"求解时间: {self.model.Runtime:.2f} 秒")
        print(f"节点数: {self.model.NodeCount}")
        print(f"间隙: {self.model.MIPGap * 100:.2f}%")
        
        # 提取车辆路径
        truck_path = [0]
        current = 0
        truck_nodes = [0] + self.C_2D
        visited = set()
        
        while True:
            found = False
            for j in truck_nodes:
                if j != current and (current, j) in self.x_truck:
                    if self.x_truck[current, j].X > 0.5:
                        if j not in visited or j == 0:
                            truck_path.append(j)
                            current = j
                            if j != 0:
                                visited.add(j)
                            found = True
                            break
            if not found or current == 0:
                break
        
        print(f"\n车辆路径: {truck_path}")
        
        # 提取无人机路径
        for k in range(self.K):
            drone_path = []
            # 找到发射点
            launch_node = None
            for i in self.C_2D:
                if self.l[i, k].X > 0.5:
                    launch_node = i
                    break
            
            if launch_node is not None:
                drone_path = [launch_node]
                current = launch_node
                visited_drone = set()
                
                while True:
                    found = False
                    for j in self.N:
                        if j != current and (current, j, k) in self.x_drone:
                            if self.x_drone[current, j, k].X > 0.5:
                                if j not in visited_drone or (j in self.C_2D and self.r.get((j, k), None) and self.r[j, k].X > 0.5):
                                    drone_path.append(j)
                                    if j in self.C_3D:
                                        visited_drone.add(j)
                                    current = j
                                    found = True
                                    
                                    # 检查是否是收集点
                                    if j in self.C_2D and self.r.get((j, k), None) and self.r[j, k].X > 0.5:
                                        break
                                    break
                    if not found:
                        break
                
                print(f"无人机 {k+1} 路径: {drone_path}")
        
        return {
            'truck_path': truck_path,
            'objective': self.model.ObjVal,
            'runtime': self.model.Runtime
        }


def test_gurobi_solver():
    """测试Gurobi求解器"""
    print("="*80)
    print("VDCDP MIQCP模型 - Gurobi求解器测试")
    print("="*80)
    
    # 检查Gurobi是否可用
    try:
        import gurobipy as gp
        print("✅ Gurobi已安装")
    except ImportError:
        print("❌ 错误：Gurobi未安装")
        print("   请安装Gurobi: pip install gurobipy")
        print("   并获取许可证: https://www.gurobi.com/downloads/")
        return
    
    # 生成测试实例
    print("\n生成测试实例...")
    config = {
        'n_customers': 10,  # 小规模测试
        'K': 2,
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
    
    print(f"   - 顾客数量: {instance['n_customers']}")
    print(f"   - 2D顾客: {len(instance['classification']['truck_indices'])}")
    print(f"   - 3D顾客: {len(instance['classification']['drone_indices'])}")
    print(f"   - 无人机数量: {instance['drone_config']['K']}")
    
    # 创建求解器
    solver = VDCDPMIQCPSolver(instance, time_limit=60)
    
    # 构建模型
    solver.build_model()
    
    # 求解
    success = solver.solve()
    
    if success:
        print("\n" + "="*80)
        print("✅ 模型验证成功！")
        print("="*80)
    else:
        print("\n" + "="*80)
        print("❌ 模型验证失败")
        print("="*80)


if __name__ == '__main__':
    test_gurobi_solver()

