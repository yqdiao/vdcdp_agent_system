// 主JavaScript文件 - 处理所有交互和可视化

let scene, camera, renderer;
let currentData = null;

// 初始化Three.js场景
function initThreeJS() {
    const container = document.getElementById('threejs-container');
    
    // 场景
    scene = new THREE.Scene();
    scene.background = new THREE.Color(0xf0f0f0);
    
    // 相机
    camera = new THREE.PerspectiveCamera(75, container.clientWidth / container.clientHeight, 0.1, 1000);
    camera.position.set(1, 1, 1);
    camera.lookAt(0, 0, 0);
    
    // 渲染器
    renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(container.clientWidth, container.clientHeight);
    container.appendChild(renderer.domElement);
    
    // 添加控制器（如果OrbitControls可用）
    let controls = null;
    if (typeof THREE.OrbitControls !== 'undefined') {
        controls = new THREE.OrbitControls(camera, renderer.domElement);
        controls.enableDamping = true;
        controls.dampingFactor = 0.1;
        // 限制旋转范围，保持视角稳定
        controls.minDistance = 1.5;
        controls.maxDistance = 5.0;
        controls.minPolarAngle = Math.PI / 6; // 30度
        controls.maxPolarAngle = Math.PI / 2.5; // 72度
        // 保存到全局变量
        threeControls = controls;
    }
    
    // 添加光源
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.6);
    scene.add(ambientLight);
    
    const directionalLight = new THREE.DirectionalLight(0xffffff, 0.8);
    directionalLight.position.set(5, 10, 5);
    scene.add(directionalLight);
    
    // 添加网格
    const gridHelper = new THREE.GridHelper(2, 20, 0x888888, 0xcccccc);
    scene.add(gridHelper);
    
    // 添加坐标轴（更大更明显，固定坐标系）
    const axesHelper = new THREE.AxesHelper(1.0); // 增大坐标轴长度
    scene.add(axesHelper);
    
    // 添加坐标轴标签（固定显示）
    const axisLabels = [
        { text: 'X', position: [1.1, 0, 0], color: 0xff0000 },
        { text: 'Y', position: [0, 1.1, 0], color: 0x00ff00 },
        { text: 'Z', position: [0, 0, 1.1], color: 0x0000ff }
    ];
    
    axisLabels.forEach(label => {
        const labelSprite = createLabel(label.text);
        labelSprite.position.set(...label.position);
        labelSprite.userData.isCustom = true;
        labelSprite.userData.isAxisLabel = true;
        scene.add(labelSprite);
    });
    
    // 添加网格平面（XY平面，Z=0）
    const gridHelperXY = new THREE.GridHelper(2, 20, 0x888888, 0xcccccc);
    gridHelperXY.rotation.x = Math.PI / 2; // 旋转到XY平面
    gridHelperXY.position.y = 0;
    gridHelperXY.userData.isCustom = true;
    gridHelperXY.userData.isGrid = true;
    scene.add(gridHelperXY);
    
    // 添加XZ平面网格（侧面视图）
    const gridHelperXZ = new THREE.GridHelper(2, 20, 0x888888, 0xcccccc);
    gridHelperXZ.rotation.z = Math.PI / 2; // 旋转到XZ平面
    gridHelperXZ.position.y = 0;
    gridHelperXZ.userData.isCustom = true;
    gridHelperXZ.userData.isGrid = true;
    scene.add(gridHelperXZ);
    
    // 动画循环
    function animate() {
        requestAnimationFrame(animate);
        if (controls) controls.update();
        renderer.render(scene, camera);
    }
    animate();
    
    // 窗口大小调整
    window.addEventListener('resize', () => {
        camera.aspect = container.clientWidth / container.clientHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(container.clientWidth, container.clientHeight);
    });
    
    // 返回controls以便后续使用
    return controls;
}

// 更新Three.js可视化
function updateThreeJS(instance, solution) {
    if (!scene) return;
    
    // 保存当前数据以便导出高清图片
    currentData = { instance, solution };
    
    // 清除旧对象
    const objectsToRemove = [];
    scene.traverse((child) => {
        if (child.userData.isCustom) {
            objectsToRemove.push(child);
        }
    });
    objectsToRemove.forEach(obj => scene.remove(obj));
    
    if (!instance || !solution) return;
    
    const depot = instance.depot;
    const customers = instance.customers;
    const demands = instance.demands;
    const classification = instance.classification;
    
    // 绘制depot
    const depotGeometry = new THREE.BoxGeometry(0.05, 0.05, 0.05);
    const depotMaterial = new THREE.MeshPhongMaterial({ color: 0xff0000 });
    const depotMesh = new THREE.Mesh(depotGeometry, depotMaterial);
    depotMesh.position.set(depot[0], depot[2] / 100, depot[1]); // 注意：Three.js使用Y-up
    depotMesh.userData.isCustom = true;
    scene.add(depotMesh);
    
    // 添加depot标签
    const depotLabel = createLabel('Depot');
    depotLabel.position.set(depot[0], depot[2] / 100 + 0.1, depot[1]);
    depotLabel.userData.isCustom = true;
    scene.add(depotLabel);
    
    // 绘制2D顾客（车辆服务，在地面上）- 完全按照主程序实现
    const truckIndices = classification.truck_indices;
    const truckDemands = classification.truck_demands || truckIndices.map(idx => demands[idx]);
    
    // 计算需求量范围用于着色
    const minTruckDemand = Math.min(...truckDemands);
    const maxTruckDemand = Math.max(...truckDemands);
    const demandRange = maxTruckDemand - minTruckDemand || 1;
    
    truckIndices.forEach((idx, i) => {
        const customer = customers[idx];
        const demand = truckDemands[i];
        
        // 使用需求量进行着色（蓝色系，类似Blues colormap）
        const normalizedDemand = (demand - minTruckDemand) / demandRange;
        const blueIntensity = Math.floor(255 * (0.3 + 0.7 * normalizedDemand));
        const color = (blueIntensity << 16) | (blueIntensity << 8) | 255; // 蓝色渐变
        
        const geometry = new THREE.SphereGeometry(0.025, 16, 16);
        const material = new THREE.MeshPhongMaterial({ 
            color: color,
            transparent: true,
            opacity: 0.8,
            emissive: 0x0000ff,
            emissiveIntensity: 0.2
        });
        const mesh = new THREE.Mesh(geometry, material);
        mesh.position.set(customer[0], 0.01, customer[1]);
        mesh.userData.isCustom = true;
        mesh.userData.type = 'truck_customer';
        scene.add(mesh);
        
        // 添加边框（蓝色）
        const edges = new THREE.EdgesGeometry(geometry);
        const edgeMaterial = new THREE.LineBasicMaterial({ color: 0x0000ff, linewidth: 2 });
        const edgeLines = new THREE.LineSegments(edges, edgeMaterial);
        edgeLines.position.copy(mesh.position);
        edgeLines.userData.isCustom = true;
        scene.add(edgeLines);
    });
    
    // 绘制3D顾客（无人机服务，在空中）- 完全按照主程序实现
    const droneIndices = classification.drone_indices;
    const droneDemands = classification.drone_demands || droneIndices.map(idx => demands[idx]);
    
    // 计算需求量范围用于着色
    const minDroneDemand = Math.min(...droneDemands);
    const maxDroneDemand = Math.max(...droneDemands);
    const droneDemandRange = maxDroneDemand - minDroneDemand || 1;
    
    droneIndices.forEach((idx, i) => {
        const customer = customers[idx];
        const demand = droneDemands[i];
        
        // 使用需求量进行着色（红色系，类似Reds colormap）
        const normalizedDemand = (demand - minDroneDemand) / droneDemandRange;
        const redIntensity = Math.floor(255 * (0.3 + 0.7 * normalizedDemand));
        const color = (255 << 16) | (redIntensity << 8) | redIntensity; // 红色渐变
        
        const geometry = new THREE.ConeGeometry(0.03, 0.1, 8);
        const material = new THREE.MeshPhongMaterial({ 
            color: color,
            transparent: true,
            opacity: 0.8,
            emissive: 0xff0000,
            emissiveIntensity: 0.2
        });
        const mesh = new THREE.Mesh(geometry, material);
        mesh.position.set(customer[0], customer[2] / 100, customer[1]);
        mesh.rotation.x = Math.PI;
        mesh.userData.isCustom = true;
        mesh.userData.type = 'drone_customer';
        scene.add(mesh);
        
        // 添加边框（红色）
        const edges = new THREE.EdgesGeometry(geometry);
        const edgeMaterial = new THREE.LineBasicMaterial({ color: 0xff0000, linewidth: 2 });
        const edgeLines = new THREE.LineSegments(edges, edgeMaterial);
        edgeLines.position.copy(mesh.position);
        edgeLines.userData.isCustom = true;
        scene.add(edgeLines);
    });
    
    // 绘制车辆路径（2D，绿色）- 完全按照主程序实现
    if (solution.truck_path && solution.truck_path.length > 1) {
        const path = solution.truck_path;
        const coords_2d = solution.coords_2d;
        
        const points = [];
        path.forEach(idx => {
            const coords = coords_2d[idx];
            points.push(new THREE.Vector3(coords[0], 0.02, coords[1])); // z=0.02确保在地面
        });
        
        // 绘制路径线（绿色实线，线宽4）
        const geometry = new THREE.BufferGeometry().setFromPoints(points);
        const material = new THREE.LineBasicMaterial({ 
            color: 0x00ff00, 
            linewidth: 4,
            opacity: 0.9,
            transparent: true
        });
        const line = new THREE.Line(geometry, material);
        line.userData.isCustom = true;
        line.userData.type = 'truck_path';
        scene.add(line);
        
        // 标记路径节点（完全按照主程序）
        path.forEach((node, i) => {
            if (node > 0) { // 不是depot
                const coords = coords_2d[node];
                const pos = new THREE.Vector3(coords[0], 0.02, coords[1]);
                
                // 添加节点标记（绿色圆点）
                const markerGeometry = new THREE.SphereGeometry(0.015, 16, 16);
                const markerMaterial = new THREE.MeshPhongMaterial({ 
                    color: 0x00ff00,
                    emissive: 0x00ff00,
                    emissiveIntensity: 0.3
                });
                const marker = new THREE.Mesh(markerGeometry, markerMaterial);
                marker.position.copy(pos);
                marker.userData.isCustom = true;
                marker.userData.type = 'truck_path_node';
                scene.add(marker);
                
                // 添加边框（黑色）
                const edges = new THREE.EdgesGeometry(markerGeometry);
                const edgeMaterial = new THREE.LineBasicMaterial({ color: 0x000000, linewidth: 1.5 });
                const edgeLines = new THREE.LineSegments(edges, edgeMaterial);
                edgeLines.position.copy(pos);
                edgeLines.userData.isCustom = true;
                scene.add(edgeLines);
                
                // 添加节点编号标签 T{node}（完全按照主程序）
                const label = createPathLabel(`T${node}`);
                label.position.set(pos.x, pos.y + 0.02, pos.z);
                label.userData.isCustom = true;
                scene.add(label);
            }
        });
    }
    
    // 绘制无人机路径（3D，不同颜色和标记）- 增强版
    const droneColors = [0xFF6B35, 0x4ECDC4, 0x95E1D3]; // 橙色、青色、浅青色
    const droneLineStyles = ['dashed', 'dotted', 'solid'];
    // 从instance或solution获取无人机名称，如果没有则使用默认名称
    let droneNames = ['Fast Type', 'Standard Type', 'Heavy Type'];
    if (instance && instance.drone_config && instance.drone_config.names) {
        droneNames = instance.drone_config.names;
    } else if (solution && solution.drone_names) {
        droneNames = solution.drone_names;
    }
    // 标签开关：默认关闭，用户勾选后才显示无人机标签
    const showDroneLabels = document.getElementById('toggle-drone-labels')?.checked || false;
    
    if (solution.drone_paths) {
        let activeDrones = 0;
        
        solution.drone_paths.forEach((path, k) => {
            if (path && path.length > 1) {
                // 过滤掉重复的depot节点
                const filteredPath = [];
                for (let i = 0; i < path.length; i++) {
                    if (i === 0 || path[i] !== path[i-1]) {
                        filteredPath.push(path[i]);
                    }
                }
                
                const droneCustomers = filteredPath.filter(idx => idx > 0);
                
                if (droneCustomers.length > 0) {
                    activeDrones++;
                    const points = [];
                    filteredPath.forEach(idx => {
                        const coords = solution.coords_3d[idx];
                        points.push(new THREE.Vector3(coords[0], coords[2] / 100, coords[1]));
                    });
                    
                    // 绘制路径线（完全按照主程序：不同线型，线宽5）
                    const geometry = new THREE.BufferGeometry().setFromPoints(points);
                    let material;
                    
                    // 线型：['--', '-.', ':'] 对应虚线、点划线、点线
                    if (k === 0) {
                        // 虚线 (--)
                        material = new THREE.LineDashedMaterial({ 
                            color: droneColors[k],
                            dashSize: 0.1,
                            gapSize: 0.05,
                            linewidth: 5,
                            opacity: 0.95,
                            transparent: true
                        });
                    } else if (k === 1) {
                        // 点划线 (-.)
                        material = new THREE.LineDashedMaterial({ 
                            color: droneColors[k],
                            dashSize: 0.05,
                            gapSize: 0.02,
                            linewidth: 5,
                            opacity: 0.95,
                            transparent: true
                        });
                    } else {
                        // 点线 (:)
                        material = new THREE.LineDashedMaterial({ 
                            color: droneColors[k],
                            dashSize: 0.02,
                            gapSize: 0.02,
                            linewidth: 5,
                            opacity: 0.95,
                            transparent: true
                        });
                    }
                    
                    const line = new THREE.Line(geometry, material);
                    if (material.isLineDashedMaterial) {
                        line.computeLineDistances();
                    }
                    line.userData.isCustom = true;
                    line.userData.droneId = k;
                    line.userData.type = 'drone_path';
                    scene.add(line);
                    
                    // 标记无人机访问的顾客（完全按照主程序：不同标记，更大更明显）
                    const markers = ['*', '^', 'D']; // 星号、三角形、菱形
                    droneCustomers.forEach((nodeIdx, idx) => {
                        const coords = solution.coords_3d[nodeIdx];
                        const pos = new THREE.Vector3(coords[0], coords[2] / 100, coords[1]);
                        
                        // 创建标记几何体（完全按照主程序）
                        let markerGeometry;
                        if (k === 0) {
                            // 星号 (*) - 使用八面体模拟星形
                            markerGeometry = new THREE.OctahedronGeometry(0.05);
                        } else if (k === 1) {
                            // 三角形 (^)
                            markerGeometry = new THREE.ConeGeometry(0.04, 0.12, 3);
                        } else {
                            // 菱形 (D) - 使用八面体
                            markerGeometry = new THREE.OctahedronGeometry(0.05);
                        }
                        
                        const markerMaterial = new THREE.MeshPhongMaterial({ 
                            color: droneColors[k],
                            transparent: true,
                            opacity: 1.0,
                            emissive: droneColors[k],
                            emissiveIntensity: 0.3
                        });
                        const marker = new THREE.Mesh(markerGeometry, markerMaterial);
                        marker.position.copy(pos);
                        if (k === 1) {
                            marker.rotation.x = Math.PI / 2;
                        }
                        marker.userData.isCustom = true;
                        marker.userData.droneId = k;
                        marker.userData.customerId = nodeIdx;
                        marker.userData.type = 'drone_customer_marker';
                        scene.add(marker);
                        
                        // 添加边框（黑色，线宽2.5）
                        const edges = new THREE.EdgesGeometry(markerGeometry);
                        const edgeMaterial = new THREE.LineBasicMaterial({ 
                            color: 0x000000, 
                            linewidth: 2.5 
                        });
                        const edgeLines = new THREE.LineSegments(edges, edgeMaterial);
                        edgeLines.position.copy(pos);
                        if (k === 1) {
                            edgeLines.rotation.x = Math.PI / 2;
                        }
                        edgeLines.userData.isCustom = true;
                        scene.add(edgeLines);
                        
                        // 标签密度控制：仅在勾选时显示，且只标记首尾节点
                        const showLabelForNode = showDroneLabels && (idx === 0 || idx === droneCustomers.length - 1);
                        if (showLabelForNode) {
                            const label = createDroneLabel(`D${k+1}-${idx+1}\n(${nodeIdx})`);
                            label.position.set(pos.x, pos.y + 0.08, pos.z);
                            label.userData.isCustom = true;
                            scene.add(label);
                        }
                    });
                    
                    // 路径汇总标签：仅在勾选时显示
                    if (points.length > 1 && showDroneLabels) {
                        const midPoint = points[Math.floor(points.length / 2)];
                        const pathLabel = createDroneLabel(`${droneNames[k]}\n(${droneCustomers.length} customers)`);
                        pathLabel.position.set(midPoint.x, midPoint.y + 0.1, midPoint.z);
                        pathLabel.userData.isCustom = true;
                        scene.add(pathLabel);
                    }
                } else if (filteredPath.length > 1) {
                    // 即使没有顾客，也显示路径（如果路径存在，完全按照主程序）
                    const points = [];
                    filteredPath.forEach(idx => {
                        const coords = solution.coords_3d[idx];
                        points.push(new THREE.Vector3(coords[0], coords[2] / 100, coords[1]));
                    });
                    
                    const geometry = new THREE.BufferGeometry().setFromPoints(points);
                    const material = new THREE.LineDashedMaterial({ 
                        color: droneColors[k],
                        dashSize: 0.02,
                        gapSize: 0.02,
                        linewidth: 2,
                        opacity: 0.5,
                        transparent: true
                    });
                    const line = new THREE.Line(geometry, material);
                    line.computeLineDistances();
                    line.userData.isCustom = true;
                    line.userData.droneId = k;
                    line.userData.type = 'drone_path_empty';
                    scene.add(line);
                    
                    const droneName = droneNames[k] || `Drone ${k+1}`;
                    const pathLabel = createDroneLabel(`${droneName} (0 customers)`);
                    if (points.length > 0) {
                        const midPoint = points[Math.floor(points.length / 2)];
                        pathLabel.position.set(midPoint.x, midPoint.y + 0.05, midPoint.z);
                    }
                    pathLabel.userData.isCustom = true;
                    scene.add(pathLabel);
                }
            }
        });
        
        // 显示活跃无人机数量（完全按照主程序）
        if (activeDrones > 0) {
            const infoText = `Active Drones: ${activeDrones}/${solution.drone_paths.length}`;
            const infoLabel = createInfoLabel(infoText);
            infoLabel.position.set(0.5, 1.0, 0.5);
            infoLabel.userData.isCustom = true;
            scene.add(infoLabel);
        }
        
        // 检查是否有未访问的3D顾客（完全按照主程序）
        const visited3dSet = new Set();
        solution.drone_paths.forEach(path => {
            path.forEach(node => {
                if (node > 0) visited3dSet.add(node);
            });
        });
        
        const missing3d = droneIndices.filter((idx, i) => {
            const nodeIdx = idx + 1; // 转换为节点索引（顾客索引+1）
            return !visited3dSet.has(nodeIdx);
        });
        
        if (missing3d.length > 0) {
            missing3d.forEach(idx => {
                const customer = customers[idx];
                const pos = new THREE.Vector3(customer[0], customer[2] / 100, customer[1]);
                
                // 红色X标记未访问的3D顾客（完全按照主程序）
                const geometry = new THREE.BoxGeometry(0.06, 0.06, 0.06);
                const material = new THREE.MeshPhongMaterial({ 
                    color: 0xff0000,
                    transparent: true,
                    opacity: 1.0
                });
                const mesh = new THREE.Mesh(geometry, material);
                mesh.position.copy(pos);
                mesh.userData.isCustom = true;
                mesh.userData.type = 'missing_drone_customer';
                scene.add(mesh);
                
                // 添加边框（黑色，线宽3）
                const edges = new THREE.EdgesGeometry(geometry);
                const edgeMaterial = new THREE.LineBasicMaterial({ color: 0x000000, linewidth: 3 });
                const edgeLines = new THREE.LineSegments(edges, edgeMaterial);
                edgeLines.position.copy(pos);
                edgeLines.userData.isCustom = true;
                scene.add(edgeLines);
                
                // 添加标签
                const label = createDroneLabel(`Unvisited\n(C${idx + 1})`);
                label.position.set(pos.x, pos.y + 0.1, pos.z);
                label.userData.isCustom = true;
                scene.add(label);
            });
        }
    }
    
    // 调整相机位置（完全按照主程序：elev=25, azim=45）
    // 主程序使用 view_init(elev=25, azim=45)，对应Three.js的相机位置
    // 固定相机位置，方便查看
    const distance = 2.5; // 稍微拉远一点
    const elev = 25 * Math.PI / 180; // 仰角
    const azim = 45 * Math.PI / 180; // 方位角
    
    camera.position.set(
        distance * Math.cos(elev) * Math.cos(azim),
        distance * Math.sin(elev),
        distance * Math.cos(elev) * Math.sin(azim)
    );
    camera.lookAt(0.5, 0.3, 0.5);
    
    // 固定相机，限制旋转范围保持视角稳定
    if (threeControls) {
        threeControls.target.set(0.5, 0.3, 0.5);
        threeControls.update();
    }
}

// 创建文本标签（简化版）
function createLabel(text) {
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d');
    canvas.width = 256;
    canvas.height = 64;
    
    context.fillStyle = 'rgba(0, 0, 0, 0.8)';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.fillStyle = 'white';
    context.font = '24px Arial';
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    context.fillText(text, canvas.width / 2, canvas.height / 2);
    
    const texture = new THREE.CanvasTexture(canvas);
    const spriteMaterial = new THREE.SpriteMaterial({ map: texture });
    const sprite = new THREE.Sprite(spriteMaterial);
    sprite.scale.set(0.2, 0.05, 1);
    
    return sprite;
}

// 创建路径标签（单行文本，用于车辆路径节点）
function createPathLabel(text) {
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d');
    canvas.width = 128;
    canvas.height = 32;
    
    context.fillStyle = 'rgba(255, 255, 255, 0.85)';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.strokeStyle = 'rgba(0, 0, 0, 0.8)';
    context.lineWidth = 1;
    context.strokeRect(0, 0, canvas.width, canvas.height);
    
    context.fillStyle = '#00ff00';
    context.font = 'bold 16px Arial';
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    context.fillText(text, canvas.width / 2, canvas.height / 2);
    
    const texture = new THREE.CanvasTexture(canvas);
    const spriteMaterial = new THREE.SpriteMaterial({ 
        map: texture,
        transparent: true,
        alphaTest: 0.1
    });
    const sprite = new THREE.Sprite(spriteMaterial);
    sprite.scale.set(0.08, 0.04, 1);
    
    return sprite;
}

// 创建无人机标签（多行文本，完全按照主程序格式）
function createDroneLabel(text) {
    const lines = text.split('\n');
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d');
    canvas.width = 256;
    canvas.height = 64 * lines.length;
    
    // 白色背景，圆角边框（模拟bbox）
    context.fillStyle = 'rgba(255, 255, 255, 0.85)';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.strokeStyle = 'rgba(0, 0, 0, 0.8)';
    context.lineWidth = 2;
    context.strokeRect(0, 0, canvas.width, canvas.height);
    
    context.fillStyle = '#333';
    context.font = 'bold 20px Arial';
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    
    lines.forEach((line, i) => {
        context.fillText(line, canvas.width / 2, (i + 0.5) * 64);
    });
    
    const texture = new THREE.CanvasTexture(canvas);
    const spriteMaterial = new THREE.SpriteMaterial({ 
        map: texture,
        transparent: true,
        alphaTest: 0.1
    });
    const sprite = new THREE.Sprite(spriteMaterial);
    sprite.scale.set(0.15, 0.15 * lines.length, 1);
    
    return sprite;
}

// 创建信息标签
function createInfoLabel(text) {
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d');
    canvas.width = 512;
    canvas.height = 128;
    
    context.fillStyle = 'rgba(255, 255, 0, 0.8)';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.fillStyle = 'rgba(0, 0, 0, 0.8)';
    context.strokeRect(0, 0, canvas.width, canvas.height);
    
    context.fillStyle = '#000';
    context.font = 'bold 32px Arial';
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    context.fillText(text, canvas.width / 2, canvas.height / 2);
    
    const texture = new THREE.CanvasTexture(canvas);
    const spriteMaterial = new THREE.SpriteMaterial({ 
        map: texture,
        transparent: true,
        alphaTest: 0.1
    });
    const sprite = new THREE.Sprite(spriteMaterial);
    sprite.scale.set(0.3, 0.15, 1);
    
    return sprite;
}

// 更新2D可视化（XY平面和XZ平面）
function update2DVisualization(instance, solution) {
    if (!instance || !solution) return;
    
    const depot = instance.depot;
    const customers = instance.customers;
    const classification = instance.classification;
    const truckIndices = classification.truck_indices;
    const droneIndices = classification.drone_indices;
    
    // ========== XY平面视图（俯视图） ==========
    const xyTraces = [];
    
    // Depot
    xyTraces.push({
        x: [depot[0]],
        y: [depot[1]],
        mode: 'markers',
        type: 'scatter',
        name: 'Depot',
        marker: { size: 15, color: 'red', symbol: 'square' },
        text: ['Depot'],
        textposition: 'top center',
        showlegend: true
    });
    
    // 2D顾客（车辆服务）
    if (truckIndices.length > 0) {
        const truckX = truckIndices.map(idx => customers[idx][0]);
        const truckY = truckIndices.map(idx => customers[idx][1]);
        const truckText = truckIndices.map(idx => `C${idx + 1}`);
        
        xyTraces.push({
            x: truckX,
            y: truckY,
            mode: 'markers+text',
            type: 'scatter',
            name: '2D顾客（车辆）',
            marker: { size: 10, color: 'blue', symbol: 'circle' },
            text: truckText,
            textposition: 'top center',
            showlegend: true
        });
    }
    
    // 3D顾客（无人机服务）- 投影到XY平面
    if (droneIndices.length > 0) {
        const droneX = droneIndices.map(idx => customers[idx][0]);
        const droneY = droneIndices.map(idx => customers[idx][1]);
        const droneText = droneIndices.map(idx => `C${idx + 1}`);
        
        xyTraces.push({
            x: droneX,
            y: droneY,
            mode: 'markers+text',
            type: 'scatter',
            name: '3D顾客（无人机）',
            marker: { size: 10, color: 'orange', symbol: 'triangle-up' },
            text: droneText,
            textposition: 'top center',
            showlegend: true
        });
    }
    
    // 车辆路径
    if (solution.truck_path && solution.truck_path.length > 1) {
        const truckPath = solution.truck_path;
        const coords_2d = solution.coords_2d;
        const pathX = truckPath.map(idx => coords_2d[idx][0]);
        const pathY = truckPath.map(idx => coords_2d[idx][1]);
        
        xyTraces.push({
            x: pathX,
            y: pathY,
            mode: 'lines+markers',
            type: 'scatter',
            name: '车辆路径',
            line: { color: 'green', width: 3 },
            marker: { size: 6, color: 'green' },
            showlegend: true
        });
    }
    
    // 无人机路径（投影到XY平面）
    if (solution.drone_paths) {
        const droneColors = ['#FF6B35', '#4ECDC4', '#95E1D3'];
        const droneNames = solution.drone_names || ['Fast Type', 'Standard Type', 'Heavy Type'];
        
        solution.drone_paths.forEach((path, k) => {
            if (path && path.length > 1) {
                const coords_3d = solution.coords_3d;
                const pathX = path.map(idx => coords_3d[idx][0]);
                const pathY = path.map(idx => coords_3d[idx][1]);
                
                xyTraces.push({
                    x: pathX,
                    y: pathY,
                    mode: 'lines+markers',
                    type: 'scatter',
                    name: `${droneNames[k]}路径`,
                    line: { color: droneColors[k], width: 2, dash: k === 0 ? 'dash' : k === 1 ? 'dot' : 'solid' },
                    marker: { size: 5, color: droneColors[k] },
                    showlegend: true
                });
            }
        });
    }
    
    const xyLayout = {
        title: 'XY平面视图（俯视图）',
        xaxis: { title: 'X坐标', range: [-0.1, 1.1] },
        yaxis: { title: 'Y坐标', range: [-0.1, 1.1], scaleanchor: 'x', scaleratio: 1 },
        width: null,
        height: 500,
        showlegend: true,
        legend: { x: 1.05, y: 1 },
        margin: { l: 50, r: 50, t: 50, b: 50 }
    };
    
    Plotly.newPlot('plotly-2d-xy', xyTraces, xyLayout, { responsive: true });
    
    // ========== XZ平面视图（侧面图） ==========
    const xzTraces = [];
    
    // Depot（Z=0）
    xzTraces.push({
        x: [depot[0]],
        y: [0],
        mode: 'markers',
        type: 'scatter',
        name: 'Depot',
        marker: { size: 15, color: 'red', symbol: 'square' },
        text: ['Depot'],
        textposition: 'top center',
        showlegend: true
    });
    
    // 2D顾客（车辆服务，Z=0）
    if (truckIndices.length > 0) {
        const truckX = truckIndices.map(idx => customers[idx][0]);
        const truckZ = truckIndices.map(idx => 0); // 2D顾客在地面
        const truckText = truckIndices.map(idx => `C${idx + 1}`);
        
        xzTraces.push({
            x: truckX,
            y: truckZ,
            mode: 'markers+text',
            type: 'scatter',
            name: '2D顾客（车辆）',
            marker: { size: 10, color: 'blue', symbol: 'circle' },
            text: truckText,
            textposition: 'top center',
            showlegend: true
        });
    }
    
    // 3D顾客（无人机服务，有Z坐标）
    if (droneIndices.length > 0) {
        const droneX = droneIndices.map(idx => customers[idx][0]);
        const droneZ = droneIndices.map(idx => customers[idx][2] / 100); // 转换为米
        const droneText = droneIndices.map(idx => `C${idx + 1}`);
        
        xzTraces.push({
            x: droneX,
            y: droneZ,
            mode: 'markers+text',
            type: 'scatter',
            name: '3D顾客（无人机）',
            marker: { size: 10, color: 'orange', symbol: 'triangle-up' },
            text: droneText,
            textposition: 'top center',
            showlegend: true
        });
    }
    
    // 车辆路径（Z=0）
    if (solution.truck_path && solution.truck_path.length > 1) {
        const truckPath = solution.truck_path;
        const coords_2d = solution.coords_2d;
        const pathX = truckPath.map(idx => coords_2d[idx][0]);
        const pathZ = truckPath.map(() => 0); // 车辆路径在地面
        
        xzTraces.push({
            x: pathX,
            y: pathZ,
            mode: 'lines+markers',
            type: 'scatter',
            name: '车辆路径',
            line: { color: 'green', width: 3 },
            marker: { size: 6, color: 'green' },
            showlegend: true
        });
    }
    
    // 无人机路径（3D路径）
    if (solution.drone_paths) {
        const droneColors = ['#FF6B35', '#4ECDC4', '#95E1D3'];
        const droneNames = solution.drone_names || ['Fast Type', 'Standard Type', 'Heavy Type'];
        
        solution.drone_paths.forEach((path, k) => {
            if (path && path.length > 1) {
                const coords_3d = solution.coords_3d;
                const pathX = path.map(idx => coords_3d[idx][0]);
                const pathZ = path.map(idx => coords_3d[idx][2] / 100); // 转换为米
                
                xzTraces.push({
                    x: pathX,
                    y: pathZ,
                    mode: 'lines+markers',
                    type: 'scatter',
                    name: `${droneNames[k]}路径`,
                    line: { color: droneColors[k], width: 2, dash: k === 0 ? 'dash' : k === 1 ? 'dot' : 'solid' },
                    marker: { size: 5, color: droneColors[k] },
                    showlegend: true
                });
            }
        });
    }
    
    const xzLayout = {
        title: 'XZ平面视图（侧面图）',
        xaxis: { title: 'X坐标', range: [-0.1, 1.1] },
        yaxis: { title: 'Z坐标（高度，米）', range: [-0.1, 1.0] },
        width: null,
        height: 500,
        showlegend: true,
        legend: { x: 1.05, y: 1 },
        margin: { l: 50, r: 50, t: 50, b: 50 }
    };
    
    Plotly.newPlot('plotly-2d-xz', xzTraces, xzLayout, { responsive: true });
}

// 更新Plotly图表（Loss / Reward / Value）
function updatePlotlyChart(lossHistory, rewardHistory, valueHistory, objectiveHistory) {
    const trace1 = {
        x: Array.from({ length: lossHistory.length }, (_, i) => i + 1),
        y: lossHistory,
        type: 'scatter',
        mode: 'lines',
        name: 'Loss',
        line: { color: '#667eea', width: 2 }
    };
    
    const trace2 = {
        x: Array.from({ length: rewardHistory.length }, (_, i) => i + 1),
        y: rewardHistory,
        type: 'scatter',
        mode: 'lines',
        name: 'Reward',
        yaxis: 'y2',
        line: { color: '#764ba2', width: 2 }
    };
    
    // 如果提供了价值曲线，则添加第三条曲线（Value / Baseline）
    const traces = [trace1, trace2];
    if (Array.isArray(valueHistory) && valueHistory.length > 0) {
        const trace3 = {
            x: Array.from({ length: valueHistory.length }, (_, i) => i + 1),
            y: valueHistory,
            type: 'scatter',
            mode: 'lines',
            name: 'Value (Critic)',
            yaxis: 'y2',
            line: { color: '#2ca02c', width: 2, dash: 'dot' }
        };
        traces.push(trace3);
    }
    
    // 如果提供了目标函数曲线，则添加第四条曲线（Objective Function）
    if (Array.isArray(objectiveHistory) && objectiveHistory.length > 0) {
        const trace4 = {
            x: Array.from({ length: objectiveHistory.length }, (_, i) => i + 1),
            y: objectiveHistory,
            type: 'scatter',
            mode: 'lines',
            name: 'Objective (总距离+惩罚)',
            yaxis: 'y3',
            line: { color: '#ff7f0e', width: 2, dash: 'dashdot' }
        };
        traces.push(trace4);
    }
    
    const layout = {
        title: 'Training Progress',
        xaxis: { title: 'Epoch' },
        yaxis: { title: 'Loss', side: 'left' },
        yaxis2: { title: 'Reward / Value', overlaying: 'y', side: 'right' },
        yaxis3: objectiveHistory && objectiveHistory.length > 0 ? {
            title: 'Objective (总距离+惩罚)',
            overlaying: 'y',
            side: 'right',
            position: 0.95
        } : undefined,
        hovermode: 'closest',
        margin: { l: 50, r: 80, t: 50, b: 50 }
    };
    
    // 移除undefined的yaxis3（如果不存在）
    if (!layout.yaxis3) {
        delete layout.yaxis3;
    }
    
    Plotly.newPlot('plotly-chart', traces, layout, { responsive: true });
}

// 更新统计信息
function updateStats(instance, solution) {
    if (!instance || !solution) return;
    
    const classification = instance.classification;
    const truckCustomers = classification.truck_indices.length;
    const droneCustomers = classification.drone_indices.length;
    
    // 更新基本统计
    if (document.getElementById('truck-customers')) {
        document.getElementById('truck-customers').textContent = truckCustomers;
    }
    if (document.getElementById('drone-customers')) {
        document.getElementById('drone-customers').textContent = droneCustomers;
    }
    
    if (solution.truck_path && document.getElementById('truck-path-length')) {
        document.getElementById('truck-path-length').textContent = solution.truck_path.length - 2;
    }
    
    // 更新无人机统计
    if (solution.drone_paths) {
        let activeDrones = 0;
        let totalDroneCustomers = 0;
        const droneStats = [];
        
        solution.drone_paths.forEach((path, k) => {
            if (path && path.length > 1) {
                const droneCustomers = path.filter(idx => idx > 0);
                if (droneCustomers.length > 0) {
                    activeDrones++;
                    totalDroneCustomers += droneCustomers.length;
                    droneStats.push({
                        id: k + 1,
                        customers: droneCustomers.length,
                        path: droneCustomers
                    });
                }
            }
        });
        
        // 更新无人机信息显示
        const droneInfoDiv = document.getElementById('drone-info');
        if (droneInfoDiv) {
            let html = `<h4>无人机配送信息 (${activeDrones} 架活跃)</h4>`;
            droneStats.forEach(stat => {
                html += `<p><strong>无人机 ${stat.id}:</strong> ${stat.customers} 个顾客 [${stat.path.join(', ')}]</p>`;
            });
            droneInfoDiv.innerHTML = html;
        }
    }
    
    // 更新约束信息
    if (solution.constraints) {
        const constraints = solution.constraints;
        const constraintDiv = document.getElementById('constraint-info');
        if (constraintDiv) {
            const status = constraints.is_valid ? '✅ 通过' : '❌ 失败';
            let html = `<h4>约束检查: ${status}</h4>`;
            html += `<p>已访问: ${constraints.visited_count} / ${truckCustomers + droneCustomers}</p>`;
            html += `<p>缺失: ${constraints.missing_count}</p>`;
            html += `<p>重复: ${constraints.duplicate_count}</p>`;
            if (constraints.missing_customers && constraints.missing_customers.length > 0) {
                html += `<p>缺失顾客: [${constraints.missing_customers.join(', ')}]</p>`;
            }
            constraintDiv.innerHTML = html;
        }
    }
}

// 开始训练
async function startTraining() {
    console.log('🚀 startTraining 函数被调用');
    
    try {
        // 获取输入值
        const n_customers_el = document.getElementById('n_customers');
        const num_epochs_el = document.getElementById('num_epochs');
        const batch_size_el = document.getElementById('batch_size');
        
        if (!n_customers_el || !num_epochs_el || !batch_size_el) {
            throw new Error('找不到输入元素');
        }
        
        const n_customers = parseInt(n_customers_el.value) || 20;
        const num_epochs = parseInt(num_epochs_el.value) || 50;
        const batch_size = parseInt(batch_size_el.value) || 4;
        
        console.log('📊 训练参数:', { n_customers, num_epochs, batch_size });
        
        // 更新UI
        const startBtn = document.getElementById('start-btn');
        const statusText = document.getElementById('status-text');
        const statusMsg = document.getElementById('status-message');
        
        if (startBtn) startBtn.disabled = true;
        if (statusText) statusText.textContent = '启动中...';
        if (statusMsg) statusMsg.textContent = '正在启动训练...';
        
        console.log('📡 发送训练请求...');
        
        // 发送请求
        const response = await fetch('/api/start_training', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ n_customers, num_epochs, batch_size })
        });
        
        console.log('📥 收到响应:', response.status, response.statusText);
        
        if (!response.ok) {
            const errorData = await response.json().catch(() => ({ error: `HTTP ${response.status}` }));
            throw new Error(errorData.error || `HTTP ${response.status}`);
        }
        
        const data = await response.json();
        console.log('✅ 训练启动响应:', data);
        
        // 立即更新状态
        if (data.status) {
            if (statusText) statusText.textContent = data.status.is_training ? '训练中...' : '就绪';
            if (statusMsg) statusMsg.textContent = data.status.message || '训练已启动';
        } else {
            if (statusText) statusText.textContent = '训练中...';
            if (statusMsg) statusMsg.textContent = '训练已启动，等待初始化...';
        }
        
        // 立即轮询一次状态
        setTimeout(() => {
            console.log('🔄 开始轮询状态...');
            pollStatus();
        }, 500);
        
    } catch (error) {
        console.error('❌ 启动训练失败:', error);
        console.error('错误堆栈:', error.stack);
        alert('启动训练失败: ' + error.message + '\n\n请查看浏览器控制台获取详细信息。');
        
        const startBtn = document.getElementById('start-btn');
        const statusText = document.getElementById('status-text');
        const statusMsg = document.getElementById('status-message');
        
        if (startBtn) startBtn.disabled = false;
        if (statusText) statusText.textContent = '就绪';
        if (statusMsg) statusMsg.textContent = '训练启动失败: ' + error.message;
    }
}

// 生成测试实例
async function generateInstance() {
    console.log('🎲 generateInstance 函数被调用');
    
    const generateBtn = document.getElementById('generate-btn');
    if (generateBtn) generateBtn.disabled = true;
    
    try {
        console.log('📡 发送生成实例请求...');
        const response = await fetch('/api/generate_instance');
        
        console.log('📥 收到响应:', response.status);
        
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }
        
        const data = await response.json();
        console.log('✅ 收到实例数据:', data);
        
        if (data.instance && data.solution) {
            updateThreeJS(data.instance, data.solution);
            updateStats(data.instance, data.solution);
            update2DVisualization(data.instance, data.solution);
            console.log('✅ 可视化已更新');
        } else {
            console.warn('⚠️ 警告: 数据格式不正确', data);
        }
        
        if (generateBtn) generateBtn.disabled = false;
    } catch (error) {
        console.error('❌ 生成实例失败:', error);
        console.error('错误堆栈:', error.stack);
        alert('生成实例失败: ' + error.message + '\n\n请查看浏览器控制台获取详细信息。');
        if (generateBtn) generateBtn.disabled = false;
    }
}

// 导出高清图片（使用后端matplotlib生成，与主程序一致）
async function exportHighResImage() {
    console.log('📷 开始导出高清图片...');
    
    // 获取当前显示的实例和方案
    if (!currentData || !currentData.instance || !currentData.solution) {
        alert('请先生成测试实例或等待训练完成后再导出图片');
        return;
    }
    
    const exportBtn = document.getElementById('export-image-btn');
    if (exportBtn) {
        exportBtn.disabled = true;
        exportBtn.textContent = '⏳ 生成中...';
    }
    
    try {
        console.log('📡 发送导出请求...');
        const response = await fetch('/api/export_image', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                instance: currentData.instance,
                solution: currentData.solution
            })
        });
        
        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.error || `HTTP ${response.status}`);
        }
        
        const data = await response.json();
        console.log('✅ 图片生成成功');
        
        // 创建下载链接
        const link = document.createElement('a');
        link.href = data.image;
        link.download = data.filename || 'vdcdp_solution_3d.png';
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        
        console.log('✅ 图片已下载');
        alert('✅ 高清图片已导出！\n\n文件名: ' + data.filename + '\n分辨率: 300 DPI（与主程序一致）');
        
    } catch (error) {
        console.error('❌ 导出图片失败:', error);
        alert('导出图片失败: ' + error.message + '\n\n请查看浏览器控制台获取详细信息。');
    } finally {
        if (exportBtn) {
            exportBtn.disabled = false;
            exportBtn.textContent = '📷 导出高清图片';
        }
    }
}

// 轮询状态
async function pollStatus() {
    try {
        const response = await fetch('/api/status');
        
        if (!response.ok) {
            console.error('状态请求失败:', response.status);
            return;
        }
        
        const status = await response.json();
        
        // 更新状态显示
        const statusTextEl = document.getElementById('status-text');
        const statusMsgEl = document.getElementById('status-message');
        const currentEpochEl = document.getElementById('current-epoch');
        const totalEpochsEl = document.getElementById('total-epochs');
        
        if (statusTextEl) {
            statusTextEl.textContent = status.is_training ? '训练中...' : '就绪';
        }
        if (statusMsgEl) {
            statusMsgEl.textContent = status.message || '等待中...';
        }
        if (currentEpochEl) {
            currentEpochEl.textContent = status.current_epoch || 0;
        }
        if (totalEpochsEl) {
            totalEpochsEl.textContent = status.total_epochs || 0;
        }
        
        // 更新进度条
        const progressFillEl = document.getElementById('progress-fill');
        if (progressFillEl && status.total_epochs > 0) {
            const progress = (status.current_epoch / status.total_epochs) * 100;
            progressFillEl.style.width = progress + '%';
            progressFillEl.textContent = Math.round(progress) + '%';
        }
        
        // 更新训练曲线（Loss / Reward / Value / Objective）
        if (status.loss_history && status.loss_history.length > 0) {
            updatePlotlyChart(
                status.loss_history,
                status.reward_history || [],
                status.value_history || [],
                status.objective_history || []  // 添加目标函数历史
            );
        }
        
        // 更新当前损失
        const currentLossEl = document.getElementById('current-loss');
        if (currentLossEl && status.loss_history && status.loss_history.length > 0) {
            const currentLoss = status.loss_history[status.loss_history.length - 1];
            currentLossEl.textContent = currentLoss.toFixed(4);
        }
        
        // 更新当前目标函数值
        const currentObjectiveEl = document.getElementById('current-objective');
        if (currentObjectiveEl && status.objective_history && status.objective_history.length > 0) {
            const currentObjective = status.objective_history[status.objective_history.length - 1];
            currentObjectiveEl.textContent = currentObjective.toFixed(4);
        }
        
        // 更新3D可视化
        if (status.current_instance && status.current_solution) {
            updateThreeJS(status.current_instance, status.current_solution);
            updateStats(status.current_instance, status.current_solution);
            update2DVisualization(status.current_instance, status.current_solution);
        }
        
        // 更新按钮状态
        const startBtnEl = document.getElementById('start-btn');
        if (startBtnEl) {
            startBtnEl.disabled = status.is_training;
        }
        
        // 如果训练完成，显示提示
        if (!status.is_training && status.current_epoch > 0 && status.current_epoch >= status.total_epochs) {
            console.log('训练完成！');
        }
        
    } catch (error) {
        console.error('轮询状态时出错:', error);
    }
}

// 导出高清图片（使用后端matplotlib生成，与主程序一致）
async function exportHighResImage() {
    console.log('📷 开始导出高清图片...');
    
    // 获取当前显示的实例和方案
    const currentInstance = currentData?.instance;
    const currentSolution = currentData?.solution;
    
    if (!currentInstance || !currentSolution) {
        alert('请先生成测试实例或等待训练完成后再导出图片');
        return;
    }
    
    const exportBtn = document.getElementById('export-image-btn');
    if (exportBtn) {
        exportBtn.disabled = true;
        exportBtn.textContent = '⏳ 生成中...';
    }
    
    try {
        console.log('📡 发送导出请求...');
        console.log('   Instance keys:', Object.keys(currentInstance || {}));
        console.log('   Solution keys:', Object.keys(currentSolution || {}));
        console.log('   Solution has coords_2d:', 'coords_2d' in (currentSolution || {}));
        console.log('   Solution has coords_3d:', 'coords_3d' in (currentSolution || {}));
        
        const response = await fetch('/api/export_image', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                instance: currentInstance,
                solution: currentSolution
            })
        });
        
        if (!response.ok) {
            const errorData = await response.json().catch(() => ({ error: `HTTP ${response.status}` }));
            const errorMsg = errorData.error || errorData.details || `HTTP ${response.status}`;
            console.error('❌ 服务器错误:', errorData);
            throw new Error(errorMsg);
        }
        
        const data = await response.json();
        console.log('✅ 图片生成成功');
        
        if (!data.image) {
            throw new Error('服务器返回的数据中没有图片数据');
        }
        
        // 创建下载链接
        const link = document.createElement('a');
        link.href = data.image;
        link.download = data.filename || 'vdcdp_solution_3d.png';
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        
        console.log('✅ 图片已下载');
        alert('✅ 高清图片已导出！\n\n文件名: ' + (data.filename || 'vdcdp_solution_3d.png') + '\n分辨率: 300 DPI（与主程序一致）');
        
    } catch (error) {
        console.error('❌ 导出图片失败:', error);
        console.error('   错误详情:', error.message);
        alert('导出图片失败: ' + error.message + '\n\n请查看浏览器控制台（F12）获取详细信息。');
    } finally {
        if (exportBtn) {
            exportBtn.disabled = false;
            exportBtn.textContent = '📷 导出高清图片';
        }
    }
}

// 函数定义完成后，立即注册到全局作用域（供onclick使用）
// 这必须在函数定义之后，但在DOMContentLoaded之前
// 使用立即执行函数确保在脚本加载时注册
(function() {
    if (typeof startTraining !== 'undefined') {
        window.startTraining = startTraining;
    }
    if (typeof generateInstance !== 'undefined') {
        window.generateInstance = generateInstance;
    }
    if (typeof exportHighResImage !== 'undefined') {
        window.exportHighResImage = exportHighResImage;
    }
})();

// 初始化
document.addEventListener('DOMContentLoaded', () => {
    console.log('✅ 页面加载完成，开始初始化...');
    
    // 再次确保函数已注册（双重保险）
    // 确保函数在全局作用域（供onclick使用）
    window.startTraining = startTraining;
    window.generateInstance = generateInstance;
    if (typeof exportHighResImage !== 'undefined') {
        window.exportHighResImage = exportHighResImage;
    }
    window.exportHighResImage = exportHighResImage;
    
    console.log('✅ 全局函数已注册:', {
        startTraining: typeof window.startTraining,
        generateInstance: typeof window.generateInstance
    });
    
    try {
        // 初始化Three.js
        initThreeJS();
        console.log('✅ Three.js 初始化完成');
        
        // 检查按钮是否存在
        const startBtn = document.getElementById('start-btn');
        const generateBtn = document.getElementById('generate-btn');
        
        if (!startBtn) {
            console.error('❌ 错误: 找不到 start-btn 按钮');
        } else {
            console.log('✅ 找到 start-btn 按钮');
            // 确保按钮事件绑定（双重绑定：onclick + addEventListener）
            startBtn.addEventListener('click', function(e) {
                console.log('🔘 开始训练按钮被点击 (addEventListener)');
                e.preventDefault();
                e.stopPropagation();
                startTraining();
            });
        }
        
        if (!generateBtn) {
            console.error('❌ 错误: 找不到 generate-btn 按钮');
        } else {
            console.log('✅ 找到 generate-btn 按钮');
            // 确保按钮事件绑定
            generateBtn.addEventListener('click', function(e) {
                console.log('🔘 生成测试实例按钮被点击 (addEventListener)');
                e.preventDefault();
                e.stopPropagation();
                generateInstance();
            });
        }
        
        // 开始轮询状态
        setInterval(pollStatus, 1000); // 每秒轮询一次
        pollStatus(); // 立即执行一次
        console.log('✅ 状态轮询已启动');
        
        // 再次确保函数在全局作用域（双重保险）
        window.startTraining = startTraining;
        window.generateInstance = generateInstance;
        
        console.log('✅ 初始化完成！');
        console.log('✅ 全局函数已注册:', {
            startTraining: typeof window.startTraining,
            generateInstance: typeof window.generateInstance
        });
        console.log('💡 提示: 如果按钮点击无反应，请查看上面的日志');
        console.log('💡 调试: 在控制台输入 startTraining() 测试函数');
    } catch (error) {
        console.error('❌ 初始化错误:', error);
        console.error('错误堆栈:', error.stack);
        alert('初始化失败: ' + error.message);
    }
});

